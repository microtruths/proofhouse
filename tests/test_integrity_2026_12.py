# tests/test_integrity_2026_12.py — five integrity fixes, December 2026
"""
Found by the 0.2.0 build and its stranger-agent test, 2026-12-12 and
2026-12-13. Each section below starts with the test that reproduced the
problem.

  1-2. A stored entry edited by hand was trusted. `gate --replay` recorded a
       verdict against the edited file and `report` printed edited prose;
       only `verify` noticed. Now every command that acts on one entry
       refuses an entry (or an ancestor) whose file no longer matches its
       hash, and a gate refuses an entry other than the one the eval ran on.
  3.   A run that failed after its validation block was spent left no trace.
       Now it leaves a `failed` row, counted as a trial.
  4.   An exploration run logged as touching validation data drew no
       comment. Now `explore`, `verify` and `report` say so. Nothing refuses.
  5.   The same values typed differently got a new data hash. Now a second
       hash, of the values, is recorded and compared too.
"""

import copy
import importlib.util
import io
import json
import os

import pytest
import yaml
from click.testing import CliRunner

from proofhouse.chain.chain import build_chain
from proofhouse.chain.hashing import content_hash
from proofhouse.cli.main import _packaged_data_path, cli
from proofhouse.core.gate_run import ProvenanceRefused, run_gate
from proofhouse.core.ledger import Ledger
from proofhouse.core.registry import EntryEdited, Registry

try:
    from tests.test_remeasure_refused import Proj
except ImportError:  # pragma: no cover - import style depends on rootdir
    from test_remeasure_refused import Proj


ENTRY_ID = "H-2026-DEMO"
FIXTURES = os.path.join(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__))), "fixtures")


def _ph(*args):
    return CliRunner().invoke(cli, list(args))


def _load_script(path, name="integrity_script"):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _ledger_rows(root):
    path = os.path.join(str(root), ".proofhouse", "ledger", "ledger.jsonl")
    with open(path) as fh:
        return [json.loads(line) for line in fh if line.strip()]


def _entry_path(root, entry_id=ENTRY_ID):
    return os.path.join(str(root), ".proofhouse", "registry",
                        "{}.yaml".format(entry_id))


def _edit_stored_entry(root, change, entry_id=ENTRY_ID):
    """Edit the stored entry file by hand, leaving its `hash` as it was."""
    path = _entry_path(root, entry_id)
    with open(path) as fh:
        entry = yaml.safe_load(fh)
    change(entry)
    with open(path, "w") as fh:
        yaml.dump(entry, fh, default_flow_style=False, sort_keys=True,
                  allow_unicode=True)


def _edit_licenses(entry):
    entry["pass_licenses"] = "A real edge, ready for real money."


def _edit_threshold(entry):
    entry["gate"]["criteria"]["g1"]["threshold"]["literal"] = "-0.5"


EDITS = [pytest.param(_edit_licenses, id="pass_licenses"),
         pytest.param(_edit_threshold, id="threshold")]


@pytest.fixture
def quickstart(tmp_path, monkeypatch, capsys):
    """The README's quick start, up to and including the recorded gate."""
    monkeypatch.chdir(str(tmp_path))
    assert _ph("init").exit_code == 0
    assert _ph("demo").exit_code == 0
    assert _ph("blocks", "add", "block.yaml").exit_code == 0
    assert _ph("explore", "--universe", "demo").exit_code == 0
    result = _ph("register", "hypothesis.yaml")
    assert result.exit_code == 0, result.output
    assert _ph("fill", ENTRY_ID, "power_check").exit_code == 0
    script = _load_script(str(tmp_path / "run_eval.py"), "qs_run_eval")
    assert script.main() == 0
    capsys.readouterr()
    result = _ph("gate", ENTRY_ID)
    assert result.exit_code == 1 and "verdict: FAIL" in result.output
    return tmp_path


def _assert_edited_refusal(result, entry_id=ENTRY_ID):
    assert result.exit_code == 1, result.output
    assert "Traceback" not in result.output
    assert result.exception is None or isinstance(result.exception,
                                                  SystemExit)
    assert "{}".format(entry_id) in result.output
    assert "no longer matches the hash it was registered with" in \
        result.output
    assert "git checkout -- " in result.output
    assert "proofhouse amend" in result.output


# ---------------------------------------------------------------------------
# Findings 1 and 2: a stored entry edited by hand
# ---------------------------------------------------------------------------

class TestEditedEntryIsRefused:

    @pytest.mark.parametrize("edit", EDITS)
    def test_gate_replay_refuses_and_records_nothing(self, quickstart, edit):
        before = _ledger_rows(quickstart)
        _edit_stored_entry(quickstart, edit)
        _assert_edited_refusal(_ph("gate", ENTRY_ID, "--replay"))
        assert _ledger_rows(quickstart) == before

    @pytest.mark.parametrize("edit", EDITS)
    def test_gate_refuses_and_records_nothing(self, quickstart, edit):
        before = _ledger_rows(quickstart)
        _edit_stored_entry(quickstart, edit)
        _assert_edited_refusal(_ph("gate", ENTRY_ID))
        assert _ledger_rows(quickstart) == before

    @pytest.mark.parametrize("edit", EDITS)
    def test_report_refuses(self, quickstart, edit):
        _edit_stored_entry(quickstart, edit)
        result = _ph("report", ENTRY_ID)
        _assert_edited_refusal(result)
        assert "ready for real money" not in result.output

    @pytest.mark.parametrize("edit", EDITS)
    def test_fill_refuses_and_records_nothing(self, quickstart, edit):
        fills = os.path.join(str(quickstart), ".proofhouse", "fills",
                             "fills.jsonl")
        with open(fills) as fh:
            before = fh.read()
        _edit_stored_entry(quickstart, edit)
        _assert_edited_refusal(_ph("fill", ENTRY_ID, "power_check"))
        with open(fills) as fh:
            assert fh.read() == before
        assert len(_ledger_rows(quickstart)) == 3

    @pytest.mark.parametrize("edit", EDITS)
    def test_amend_refuses_and_records_nothing(self, quickstart, edit):
        with open(_entry_path(quickstart)) as fh:
            successor = yaml.safe_load(fh)
        for key in ("hash", "prev", "registered_utc", "created_utc"):
            successor.pop(key, None)
        successor["id"] = "H-2026-DEMO2"
        successor["depends_on"] = [ENTRY_ID]
        successor["validation_blocks"] = []
        successor["pass_licenses"] = "Nothing at all."
        with open("successor.yaml", "w") as fh:
            yaml.safe_dump(successor, fh)

        _edit_stored_entry(quickstart, edit)
        result = _ph("amend", ENTRY_ID, "successor.yaml",
                     "--rationale", "r", "--impact", "i")
        _assert_edited_refusal(result)
        assert not os.path.exists(_entry_path(quickstart, "H-2026-DEMO2"))
        assert not os.path.exists(os.path.join(
            str(quickstart), ".proofhouse", "amendments", "amendments.jsonl"))
        assert len(_ledger_rows(quickstart)) == 3

    def test_screen_refuses(self, quickstart):
        _edit_stored_entry(quickstart, _edit_licenses)
        _assert_edited_refusal(_ph("screen", ENTRY_ID, "--q", "0.1"))
        assert len(_ledger_rows(quickstart)) == 3

    @pytest.mark.parametrize("edit", EDITS)
    def test_verify_still_reports_the_chain_error(self, quickstart, edit):
        _edit_stored_entry(quickstart, edit)
        result = _ph("verify")
        assert result.exit_code == 1, result.output
        assert "[chain] registry" in result.output
        assert "does not match recomputed hash" in result.output
        assert "Traceback" not in result.output

    @pytest.mark.parametrize("edit", EDITS)
    def test_status_still_lists(self, quickstart, edit):
        _edit_stored_entry(quickstart, edit)
        result = _ph("status")
        assert result.exit_code == 0, result.output
        assert ENTRY_ID in result.output
        assert "Chain: ✗ 1 error(s)" in result.output

    def test_an_unedited_registry_behaves_as_before(self, quickstart):
        result = _ph("gate", ENTRY_ID, "--replay")
        assert result.exit_code == 1, result.output
        assert "verdict: FAIL" in result.output
        assert _ledger_rows(quickstart)[-1]["kind"] == "maintenance"
        result = _ph("report", ENTRY_ID)
        assert result.exit_code == 0, result.output
        assert "BOUND" in result.output
        assert _ph("verify").exit_code == 0

    def test_an_edited_ancestor_refuses_the_successor(self, quickstart):
        with open(_entry_path(quickstart)) as fh:
            successor = yaml.safe_load(fh)
        for key in ("hash", "prev", "registered_utc", "created_utc"):
            successor.pop(key, None)
        successor["id"] = "H-2026-DEMO2"
        successor["depends_on"] = [ENTRY_ID]
        successor["validation_blocks"] = []
        successor["pass_licenses"] = "Nothing at all."
        with open("successor.yaml", "w") as fh:
            yaml.safe_dump(successor, fh)
        result = _ph("amend", ENTRY_ID, "successor.yaml",
                     "--rationale", "r", "--impact", "i")
        assert result.exit_code == 0, result.output

        _edit_stored_entry(quickstart, _edit_licenses)
        before = _ledger_rows(quickstart)
        for args in (("gate", "H-2026-DEMO2"), ("report", "H-2026-DEMO2"),
                     ("fill", "H-2026-DEMO2", "power_check")):
            _assert_edited_refusal(_ph(*args))
        assert _ledger_rows(quickstart) == before
        assert _ph("status").exit_code == 0
        verified = _ph("verify")
        assert verified.exit_code == 1
        assert "Traceback" not in verified.output

    def test_quickstart_eval_script_prints_one_line(self, quickstart,
                                                    capsys):
        _edit_stored_entry(quickstart, _edit_licenses)
        script = _load_script(str(quickstart / "run_eval.py"), "qs_edited")
        before = _ledger_rows(quickstart)
        assert script.main() == 1
        out = capsys.readouterr().out
        assert out.startswith("REFUSED: ")
        assert len(out.strip().splitlines()) == 1
        assert "no longer matches the hash" in out
        assert _ledger_rows(quickstart) == before

    def test_template_eval_script_prints_one_line(self, quickstart, capsys):
        with open(_packaged_data_path("templates", "run_eval.py")) as fh:
            text = fh.read()
        text = text.replace('"FILL-entry-id"', repr(ENTRY_ID))
        text = text.replace('"FILL-data-file.csv"', repr("returns.csv"))
        with open("template_eval.py", "w") as fh:
            fh.write(text)
        _edit_stored_entry(quickstart, _edit_licenses)
        script = _load_script(str(quickstart / "template_eval.py"),
                              "tmpl_edited")
        assert script.main() == 1
        out = capsys.readouterr().out
        assert out.startswith("REFUSED: ")
        assert "no longer matches the hash" in out
        assert len(out.strip().splitlines()) == 1

    def test_prompts_eval_script_prints_one_line(self, tmp_path, monkeypatch,
                                                 capsys):
        monkeypatch.chdir(str(tmp_path))
        assert _ph("init").exit_code == 0
        assert _ph("demo", "--example", "prompts").exit_code == 0
        assert _ph("blocks", "add", "dev_block.yaml").exit_code == 0
        assert _ph("blocks", "add", "test_block.yaml").exit_code == 0
        result = _ph("register", "hypothesis.yaml")
        assert result.exit_code == 0, result.output
        _edit_stored_entry(tmp_path, _edit_licenses, "H-2026-PROMPT")
        script = _load_script(str(tmp_path / "run_eval.py"), "pr_edited")
        assert script.main() == 1
        out = capsys.readouterr().out
        assert out.startswith("REFUSED: ")
        assert "no longer matches the hash" in out
        assert len(out.strip().splitlines()) == 1


class TestGetEntryChecksTheHash:

    def test_edited_file_raises_a_value_error_naming_the_file(self,
                                                             quickstart):
        _edit_stored_entry(quickstart, _edit_licenses)
        registry = Registry(os.path.join(str(quickstart), ".proofhouse",
                                         "registry"))
        with pytest.raises(EntryEdited) as exc:
            registry.get_entry(ENTRY_ID)
        assert isinstance(exc.value, ValueError)
        message = str(exc.value)
        assert ENTRY_ID in message and "H-2026-DEMO.yaml" in message
        assert "\n" not in message

    def test_check_hash_false_reads_the_edited_file(self, quickstart):
        _edit_stored_entry(quickstart, _edit_licenses)
        registry = Registry(os.path.join(str(quickstart), ".proofhouse",
                                         "registry"))
        entry = registry.get_entry(ENTRY_ID, check_hash=False)
        assert entry["pass_licenses"].startswith("A real edge")

    def test_a_missing_entry_is_still_a_key_error(self, quickstart):
        registry = Registry(os.path.join(str(quickstart), ".proofhouse",
                                         "registry"))
        with pytest.raises(KeyError):
            registry.get_entry("H-NOPE")

    @pytest.mark.parametrize("fixture", sorted(
        f for f in os.listdir(FIXTURES) if f.endswith(".yaml")))
    @pytest.mark.parametrize("version", [1, 2])
    def test_older_records_read_clean(self, tmp_path, fixture, version):
        """Records as the version-1 and version-2 tools wrote them: no
        registered_utc, and a v1 record without the v2 fields."""
        with open(os.path.join(FIXTURES, fixture)) as fh:
            entry = yaml.safe_load(fh)
        entry.pop("registered_utc", None)
        entry["schema_version"] = version
        if version < 2:
            for key in ("p_value_sidedness", "fdr_method",
                        "fdr_method_justification"):
                entry.pop(key, None)
        other = copy.deepcopy(entry)
        other["id"] = entry["id"] + "-B"
        registry_dir = os.path.join(str(tmp_path), "registry")
        os.makedirs(registry_dir)
        for record in build_chain([entry, other]):
            with open(os.path.join(registry_dir,
                                   record["id"] + ".yaml"), "w") as fh:
                yaml.dump(record, fh, default_flow_style=False,
                          sort_keys=True, allow_unicode=True)
        registry = Registry(registry_dir)
        assert registry.verify()[0]
        assert registry.get_entry(entry["id"])["id"] == entry["id"]
        assert registry.get_entry(other["id"])["id"] == other["id"]


class TestGateChecksTheEntryTheEvalRanOn:

    def test_eval_row_records_the_entry_hash(self, quickstart):
        rows = _ledger_rows(quickstart)
        eval_row = [r for r in rows if r["kind"] == "eval"][0]
        registry = Registry(os.path.join(str(quickstart), ".proofhouse",
                                         "registry"))
        assert eval_row["entry_hash"] == registry.get_entry(ENTRY_ID)["hash"]

    @pytest.mark.parametrize("kind", ["gate", "maintenance"])
    def test_a_different_entry_is_refused(self, kind):
        p = Proj()
        try:
            p.register("H-A", ["V-1"])
            run = p.eval("H-A")
            if kind == "maintenance":
                p.gate("H-A", run.run_id)
            stored = p.entry("H-A")
            changed = copy.deepcopy(stored)
            changed["gate"]["criteria"]["g1"]["threshold"] = {
                "literal": "-1"}
            changed["hash"] = content_hash(changed)
            before = p.rows()
            with pytest.raises(ProvenanceRefused) as exc:
                run_gate(changed, run.run_id, p.ledger(), p.manifests,
                         block_registry=p.blocks(), kind=kind,
                         registry=p.registry())
            message = str(exc.value)
            assert stored["hash"] in message and changed["hash"] in message
            assert "changed between the eval and the gate" in message
            assert p.rows() == before
        finally:
            p.cleanup()

    def test_the_composed_entry_is_accepted_with_the_registered_hash(self):
        p = Proj()
        try:
            p.register("H-A", ["V-1"])
            run = p.eval("H-A")
            stored = p.entry("H-A")
            composed = copy.deepcopy(stored)
            composed["note_from_fills"] = "composed"
            composed["hash"] = content_hash(composed)
            with pytest.raises(ProvenanceRefused):
                run_gate(composed, run.run_id, p.ledger(), p.manifests,
                         block_registry=p.blocks(), registry=p.registry())
            verdict, _ = run_gate(
                composed, run.run_id, p.ledger(), p.manifests,
                block_registry=p.blocks(), registry=p.registry(),
                registered_entry_hash=stored["hash"])
            assert p.rows()[-1]["kind"] == "gate"
        finally:
            p.cleanup()

    def test_an_eval_row_without_entry_hash_is_not_checked(self):
        """Every eval row written before this change has no entry_hash."""
        p = Proj()
        try:
            p.register("H-A", ["V-1"])

            class OldLedger(Ledger):
                def append_row(self, *args, **kwargs):
                    kwargs.pop("entry_hash", None)
                    return Ledger.append_row(self, *args, **kwargs)

            from proofhouse.adapters.csv_adapter import CSVAdapter
            from proofhouse.eval.runner import run_eval
            run = run_eval(entry=p.entry("H-A"),
                           adapter=CSVAdapter(p.data_a),
                           block_registry=p.blocks(),
                           ledger=OldLedger(os.path.join(
                               p.ph, "ledger", "ledger.jsonl")),
                           stage=2, manifests_dir=p.manifests,
                           registry=p.registry())
            assert "entry_hash" not in p.rows()[-1]
            changed = p.entry("H-A")
            changed["pass_licenses"] = "different words"
            changed["hash"] = content_hash(changed)
            run_gate(changed, run.run_id, p.ledger(), p.manifests,
                     block_registry=p.blocks(), registry=p.registry())
            assert p.rows()[-1]["kind"] == "gate"
        finally:
            p.cleanup()


# ---------------------------------------------------------------------------
# Finding 3: a run that fails after its block is spent
# ---------------------------------------------------------------------------

CRASHING_ARTIFACT = '''
from proofhouse.eval.stats import panel_ic
from proofhouse.eval.types import Diagnostics, ScoredResult


def run(data, parameters):
    returns = [r for _, r in data]
    if any(abs(r) > 0.5 for r in returns):
        raise RuntimeError("a return above 50% cannot be right\\nsecond line")
    return list(returns), list(returns)


def score_fn(predictions, outcomes, trial_count):
    scored = ScoredResult(statistic="panel_ic",
                          value=panel_ic(predictions, outcomes),
                          trial_count=trial_count)
    return scored, Diagnostics()
'''


class NoRowsAdapter:
    """A custom adapter whose file turned out to hold no rows."""
    data_hash = "sha256:" + "0" * 64

    def load_returns(self):
        return []


def _failed_rows(p):
    return [r for r in p.rows() if r["kind"] == "failed"]


@pytest.fixture
def proj():
    p = Proj()
    yield p
    p.cleanup()


def _crashing_entry(p, entry_id="H-C"):
    from proofhouse.core.artifact_pin import create_implementation_pin
    try:
        from tests.test_scoring_pin_and_single_eval import _entry
    except ImportError:  # pragma: no cover
        from test_scoring_pin_and_single_eval import _entry
    path = os.path.join(p.dir, "crashing.py")
    with open(path, "w") as fh:
        fh.write(CRASHING_ARTIFACT)
    p.registry().register(_entry(entry_id, create_implementation_pin(path),
                                 ["V-1"]))
    bad = os.path.join(p.dir, "bad.csv")
    with open(p.data_a) as fh:
        text = fh.read()
    with open(bad, "w") as fh:
        fh.write(text + "2024-01-21,9.9\n")
    return bad


def _run(p, entry_id, adapter, **kwargs):
    from proofhouse.eval.runner import run_eval
    return run_eval(entry=p.entry(entry_id), adapter=adapter,
                    block_registry=p.blocks(), ledger=p.ledger(), stage=2,
                    manifests_dir=p.manifests, registry=p.registry(),
                    **kwargs)


def _bad_score_fn(predictions, outcomes, trial_count):
    from proofhouse.eval.types import Diagnostics
    return {"panel_ic": 0.9}, Diagnostics()


def _fail_once(p, case):
    """Make one run fail after the block is spent. Returns (entry_id,
    exception type name, a callable that runs the repaired eval)."""
    from proofhouse.adapters.csv_adapter import CSVAdapter
    if case == "artifact":
        bad = _crashing_entry(p)
        with pytest.raises(RuntimeError) as exc:
            _run(p, "H-C", CSVAdapter(bad))
        assert "cannot be right" in str(exc.value)
        return "H-C", "RuntimeError", lambda: _run(p, "H-C",
                                                   CSVAdapter(p.data_a))
    p.register("H-F", ["V-1"])
    if case == "score_type":
        with pytest.raises(TypeError):
            _run(p, "H-F", CSVAdapter(p.data_a), score_fn=_bad_score_fn)
        return "H-F", "TypeError", lambda: _run(p, "H-F",
                                                CSVAdapter(p.data_a))
    with pytest.raises(ValueError) as exc:
        _run(p, "H-F", NoRowsAdapter())
    assert "at least 2 observations" in str(exc.value)
    return "H-F", "ValueError", lambda: _run(p, "H-F", CSVAdapter(p.data_a))


CASES = ["artifact", "score_type", "empty_data"]


class TestAFailedRunIsRecorded:

    @pytest.mark.parametrize("case", CASES)
    def test_the_failed_row(self, proj, case):
        before = proj.ledger().count_trials("test-universe")
        entry_id, exc_type, _ = _fail_once(proj, case)
        assert proj.spenders("V-1") == [entry_id]
        rows = proj.rows()
        assert [r["kind"] for r in rows] == ["failed"]
        row = rows[0]
        assert row["registry_ref"] == entry_id
        assert row["universe"] == "test-universe"
        assert row["stage"] == 2
        assert row["segment"] == "V"
        assert row["blocks_touched"] == ["V-1"]
        assert row["code_hash"] == proj.entry(entry_id)["signal"][
            "implementation"]["sha256"]
        assert row["data_hash"].startswith("sha256:")
        assert row["entry_hash"] == proj.entry(entry_id)["hash"]
        assert row["outcome"].startswith("failed: {}: ".format(exc_type))
        assert "\n" not in row["outcome"]
        assert len(row["outcome"]) <= len("failed: : ") + len(exc_type) + 200
        for absent in ("result_hash", "manifest_hash", "p_value"):
            assert absent not in row
        assert proj.manifest_files() == []
        assert proj.ledger().count_trials("test-universe") == before + 1

    @pytest.mark.parametrize("case", CASES)
    def test_rerun_gate_report_and_verify(self, proj, case):
        entry_id, _, repaired = _fail_once(proj, case)
        failed_id = _failed_rows(proj)[0]["run_id"]
        run = repaired()
        rows = proj.rows()
        assert [r["kind"] for r in rows] == ["failed", "eval"]
        assert rows[-1]["run_id"] == run.run_id
        assert proj.ledger().count_trials("test-universe") == 2

        gated = proj.cli("gate", entry_id)
        assert "source eval run {}".format(run.run_id) in gated.output, \
            gated.output
        reported = proj.cli("report", entry_id)
        assert reported.exit_code == 0, reported.output
        assert failed_id in reported.output
        assert "counted as a trial" in reported.output

        verified = proj.cli("verify")
        assert verified.exit_code == 0, verified.output
        assert "[ledger] {}".format(failed_id) in verified.output
        assert "failed after" in verified.output

    def test_the_original_exception_is_raised_unchanged(self, proj):
        p = proj
        bad = _crashing_entry(p)
        from proofhouse.adapters.csv_adapter import CSVAdapter
        with pytest.raises(RuntimeError) as exc:
            _run(p, "H-C", CSVAdapter(bad))
        assert str(exc.value) == ("a return above 50% cannot be right\n"
                                  "second line")
        assert _failed_rows(p)[0]["outcome"] == (
            "failed: RuntimeError: a return above 50% cannot be right")

    def test_a_long_message_is_cut_to_200_characters(self, proj):
        proj.register("H-F", ["V-1"])

        def long_failure(predictions, outcomes, trial_count):
            raise RuntimeError("x" * 500)

        from proofhouse.adapters.csv_adapter import CSVAdapter
        with pytest.raises(RuntimeError):
            _run(proj, "H-F", CSVAdapter(proj.data_a), score_fn=long_failure)
        assert _failed_rows(proj)[0]["outcome"] == (
            "failed: RuntimeError: " + "x" * 200)

    def test_if_the_failed_row_cannot_be_written_the_original_is_raised(
            self, proj, monkeypatch):
        proj.register("H-F", ["V-1"])
        original = Ledger.append_row

        def refuse_failed(self, *args, **kwargs):
            if kwargs.get("kind") == "failed":
                raise OSError("disk full")
            return original(self, *args, **kwargs)

        monkeypatch.setattr(Ledger, "append_row", refuse_failed)
        from proofhouse.adapters.csv_adapter import CSVAdapter
        with pytest.raises(TypeError):
            _run(proj, "H-F", CSVAdapter(proj.data_a),
                 score_fn=_bad_score_fn)

    def test_a_refusal_before_the_block_is_spent_records_nothing(self, proj):
        proj.register("H-F", ["V-1"])
        run = proj.eval("H-F")
        with pytest.raises(ValueError):
            proj.eval("H-F")
        assert [r["kind"] for r in proj.rows()] == ["eval"]
        assert run.run_id == proj.rows()[0]["run_id"]

    def test_a_failed_row_is_not_a_measurement(self, proj):
        """A parent with only a failed run does not stop a successor."""
        from proofhouse.core.lineage import is_measurement
        _fail_once(proj, "score_type")
        assert not is_measurement(_failed_rows(proj)[0])
        successor = proj.amend("H-F", "H-F2", [])
        run = proj.eval(successor["id"])
        assert proj.rows()[-1]["run_id"] == run.run_id

    def test_failed_row_stage_1(self, proj):
        """A stage-1 run that fails is recorded at stage 1."""
        from proofhouse.adapters.csv_adapter import CSVAdapter
        from proofhouse.eval.runner import run_eval
        try:
            from tests.test_scoring_pin_and_single_eval import _entry
        except ImportError:  # pragma: no cover
            from test_scoring_pin_and_single_eval import _entry
        entry = _entry("H-S", proj.pin, ["S-1"])
        with pytest.raises(TypeError):
            run_eval(entry=entry, adapter=CSVAdapter(proj.data_a),
                     block_registry=proj.blocks(), ledger=proj.ledger(),
                     stage=1, manifests_dir=proj.manifests,
                     score_fn=_bad_score_fn)
        row = _failed_rows(proj)[0]
        assert row["stage"] == 1 and row["segment"] == "S1"


class TestFailedRowsAreCounted:

    def _ledger(self, tmp_path):
        return Ledger(os.path.join(str(tmp_path), "ledger.jsonl"))

    def _row(self, ledger, kind, stage=None, code="c", data="d"):
        ledger.append_row(code_hash=code, data_hash=data, universe="u",
                          kind=kind, blocks_touched=[], stats_scored=[],
                          stage=stage)

    def test_each_failed_row_counts_once(self, tmp_path):
        ledger = self._ledger(tmp_path)
        for _ in range(3):
            self._row(ledger, "failed", stage=2)
        assert ledger.count_trials("u") == 3
        assert ledger.count_trials_stage2("u") == 3

    def test_a_failed_row_never_makes_an_eval_a_duplicate(self, tmp_path):
        ledger = self._ledger(tmp_path)
        self._row(ledger, "failed", stage=2)
        self._row(ledger, "eval", stage=2)
        assert ledger.count_trials("u") == 2
        assert ledger.count_trials_stage2("u") == 2

    def test_an_eval_never_makes_a_failed_row_a_duplicate(self, tmp_path):
        ledger = self._ledger(tmp_path)
        self._row(ledger, "eval", stage=2)
        self._row(ledger, "failed", stage=2)
        self._row(ledger, "eval", stage=2)       # a true duplicate
        assert ledger.count_trials("u") == 2
        assert ledger.count_trials_stage2("u") == 2

    def test_stage_1_failed_row_is_left_out_of_the_stage_2_count(self,
                                                                 tmp_path):
        ledger = self._ledger(tmp_path)
        self._row(ledger, "failed", stage=1)
        assert ledger.count_trials("u") == 1
        assert ledger.count_trials_stage2("u") == 0

    def test_failed_row_with_no_stage_counts_at_stage_2(self, tmp_path):
        ledger = self._ledger(tmp_path)
        self._row(ledger, "failed")
        assert ledger.count_trials_stage2("u") == 1


class TestVerifyWarnsOnSpentBlocksWithNoRow:

    def _spent_silently(self, proj):
        """The state the old version left after a crash: the block names
        the entry as its spender, and the ledger holds nothing by it."""
        proj.register("H-OLD", ["V-1"])
        proj.blocks().consume_block("V-1", "H-OLD")
        assert proj.rows() == []

    def test_warns(self, proj):
        self._spent_silently(proj)
        result = proj.cli("verify")
        assert result.exit_code == 0, result.output
        assert "WARNING [blocks] V-1" in result.output
        assert "H-OLD" in result.output
        assert "no eval, gate or failed row" in result.output

    def test_a_consumption_note_clears_it(self, proj):
        self._spent_silently(proj)
        proj.blocks().acknowledge_consumption(
            "V-1", "H-OLD", "a crashed run read it", "2026-12-13T00:00:00Z")
        result = proj.cli("verify")
        assert "no eval, gate or failed row" not in result.output

    def test_a_recorded_run_clears_it(self, proj):
        proj.register("H-A", ["V-1"])
        proj.eval("H-A")
        result = proj.cli("verify")
        assert "no eval, gate or failed row" not in result.output

    def test_a_failed_row_clears_it_and_warns_on_its_own(self, proj):
        _fail_once(proj, "score_type")
        result = proj.cli("verify")
        assert "no eval, gate or failed row" not in result.output
        assert "failed after" in result.output

    def test_a_comma_joined_row_clears_it(self, proj):
        proj.register("H-OLD", ["V-1"])
        proj.blocks().consume_block("V-1", "H-OLD")
        proj.ledger().append_row(
            code_hash="c", data_hash="d", universe="test-universe",
            kind="eval", blocks_touched="V-2,V-1", stats_scored=[],
            registry_ref="H-OLD", stage=2)
        result = proj.cli("verify")
        assert "no eval, gate or failed row" not in result.output


def test_csv_adapter_refuses_a_file_with_no_data_rows(tmp_path):
    from proofhouse.adapters.csv_adapter import CSVAdapter
    for name, text in (("empty.csv", ""), ("header.csv", "date,return\n"),
                       ("blank.csv", "date,return\n\n  \n")):
        path = str(tmp_path / name)
        with open(path, "w") as fh:
            fh.write(text)
        with pytest.raises(ValueError) as exc:
            CSVAdapter(path)
        assert "no data rows" in str(exc.value)
        assert path in str(exc.value)


def test_quickstart_with_an_empty_returns_file_spends_nothing(
        tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(str(tmp_path))
    for args in (("init",), ("demo",), ("blocks", "add", "block.yaml"),
                 ("register", "hypothesis.yaml")):
        assert _ph(*args).exit_code == 0
    with open("returns.csv", "w") as fh:
        fh.write("date,return\n")
    script = _load_script(str(tmp_path / "run_eval.py"), "qs_empty")
    assert script.main() == 1
    out = capsys.readouterr().out
    assert "no data rows" in out and "Nothing was spent" in out
    assert _ledger_rows(tmp_path) == []
    blocks = yaml.safe_load(open(".proofhouse/blocks/blocks.yaml"))
    assert not blocks["blocks"][0].get("consumed_by")


# ---------------------------------------------------------------------------
# Finding 4: an exploration run logged as touching validation data
# ---------------------------------------------------------------------------

class TestExploreNotesValidationBlocks:

    def test_notes_validation_reserve_and_unknown_blocks(self, proj):
        try:
            from tests.test_scoring_pin_and_single_eval import _block
        except ImportError:  # pragma: no cover
            from test_scoring_pin_and_single_eval import _block
        proj.blocks().add_block(_block("R-1", segment="R"))
        result = proj.cli("explore", "--universe", "u", "-b", "V-1",
                          "-b", "R-1,S-1", "-b", "NOPE")
        assert result.exit_code == 0, result.output
        out = result.output
        assert "V-1 is a validation block" in out
        assert "R-1 is a reserve block" in out
        assert ("this run is now on record as having touched it" in out)
        assert "NOPE is not in the block registry" in out
        assert "S-1" not in out
        # What explore writes is unchanged: the values as given.
        assert proj.rows()[-1]["blocks_touched"] == ["V-1", "R-1,S-1",
                                                     "NOPE"]
        assert "Trial count: 1" in out

    def test_no_note_without_blocks(self, proj):
        result = proj.cli("explore", "--universe", "u")
        assert result.exit_code == 0
        assert "note:" not in result.output


def _explore(proj, blocks, universe="other-universe"):
    proj.ledger().append_row(
        code_hash="git:abc", data_hash="manual", universe=universe,
        kind="explore", blocks_touched=blocks, stats_scored=[],
        outcome="counted rows only")
    return proj.rows()[-1]["run_id"]


EXPLORE_SHAPES = [
    pytest.param(["V-1"], id="list"),
    pytest.param("S-1,V-1", id="comma-joined-string"),
    pytest.param(["S-1,V-1"], id="list-of-comma-joined-string"),
]


class TestVerifyAndReportShowExplorationOfValidationData:

    @pytest.mark.parametrize("blocks", EXPLORE_SHAPES)
    def test_explore_before_the_eval_warns(self, proj, blocks):
        explore_id = _explore(proj, blocks)
        proj.register("H-A", ["V-1"])
        run = proj.eval("H-A")
        result = proj.cli("verify")
        assert result.exit_code == 0, result.output
        line = [l for l in result.output.splitlines()
                if "[exploration]" in l]
        assert len(line) == 1, result.output
        assert run.run_id in line[0] and "H-A" in line[0]
        assert explore_id in line[0] and "V-1" in line[0]
        assert ("logs these exploration runs as having touched this data "
                "before it was used for validation") in line[0]
        assert "outcome text" in line[0]

        proj.gate("H-A", run.run_id)
        reported = proj.cli("report", "H-A")
        assert reported.exit_code == 0, reported.output
        lines = [l for l in reported.output.splitlines()
                 if l.startswith("explored:")]
        assert len(lines) == 1
        assert explore_id in lines[0] and "V-1" in lines[0]

    def test_explore_after_the_eval_does_not_warn(self, proj):
        proj.register("H-A", ["V-1"])
        run = proj.eval("H-A")
        _explore(proj, ["V-1"])
        result = proj.cli("verify")
        assert "[exploration]" not in result.output
        proj.gate("H-A", run.run_id)
        assert "explored:" not in proj.cli("report", "H-A").output

    def test_explore_of_other_blocks_does_not_warn(self, proj):
        _explore(proj, ["V-2", "S-1"])
        proj.register("H-A", ["V-1"])
        proj.eval("H-A")
        assert "[exploration]" not in proj.cli("verify").output

    def test_a_stage_1_eval_does_not_warn(self, proj):
        from proofhouse.adapters.csv_adapter import CSVAdapter
        from proofhouse.eval.runner import run_eval
        try:
            from tests.test_scoring_pin_and_single_eval import _entry
        except ImportError:  # pragma: no cover
            from test_scoring_pin_and_single_eval import _entry
        _explore(proj, ["S-1"])
        run_eval(entry=_entry("H-S", proj.pin, ["S-1"]),
                 adapter=CSVAdapter(proj.data_a),
                 block_registry=proj.blocks(), ledger=proj.ledger(),
                 stage=1, manifests_dir=proj.manifests)
        assert "[exploration]" not in proj.cli("verify").output

    def test_explore_is_never_refused(self, proj):
        proj.register("H-A", ["V-1"])
        proj.eval("H-A")
        result = proj.cli("explore", "--universe", "test-universe",
                          "-b", "V-1")
        assert result.exit_code == 0
        assert proj.rows()[-1]["kind"] == "explore"


# ---------------------------------------------------------------------------
# Finding 5: the same values typed differently
# ---------------------------------------------------------------------------

SHIPPED_DATA_HASHES = {
    ("quickstart", "returns.csv"):
        "sha256:b18682fb633f9734d438cedcfd0b25e021b2751d485d964f948f0c3f8f19f17f",
    ("prompts", "dev_scores.csv"):
        "sha256:a35af18498942732494121243e2b60817423052e77f296d4b24a6c63019e3b0f",
    ("prompts", "test_scores.csv"):
        "sha256:ca12adb224871e268dcb70695b4c47ace9ca57416902aeeeca1b8cc958aa4eb9",
}

BASE = "date,return\n2024-01-01,0.274\n2024-01-02,-0.5\n2024-01-03,0\n"


def _csv(tmp_path, name, text):
    path = str(tmp_path / name)
    with io.open(path, "w", newline="") as fh:
        fh.write(text)
    return path


class TestTheValuesHash:

    @pytest.mark.parametrize("key", sorted(SHIPPED_DATA_HASHES))
    def test_the_text_hash_of_the_shipped_examples_is_unchanged(self, key):
        from proofhouse.adapters.csv_adapter import CSVAdapter
        path = _packaged_data_path("examples", *key)
        assert CSVAdapter(path).data_hash == SHIPPED_DATA_HASHES[key]

    @pytest.mark.parametrize("text", [
        pytest.param(BASE.replace("0.274", "0.2740"), id="trailing-zero"),
        pytest.param(BASE.replace("0.274", "2.74e-1"), id="exponent"),
        pytest.param(BASE.replace("0.274", "+0.274"), id="plus-sign"),
        pytest.param(BASE.replace(",0\n", ",-0\n"), id="negative-zero"),
        pytest.param(BASE.replace(",0\n", ",0.000\n"), id="zero-with-zeros"),
        pytest.param("date,return\n" + "".join(reversed(
            BASE.splitlines(True)[1:])), id="reversed-rows"),
        pytest.param(BASE.replace(",0.274", ", 0.274 "), id="whitespace"),
        pytest.param(BASE.replace("\n", "\r\n"), id="windows-endings"),
        pytest.param(BASE + "\n\n", id="blank-lines"),
    ])
    def test_same_values_same_hash(self, tmp_path, text):
        from proofhouse.adapters.csv_adapter import CSVAdapter
        base = CSVAdapter(_csv(tmp_path, "a.csv", BASE))
        other = CSVAdapter(_csv(tmp_path, "b.csv", text))
        assert other.data_values_hash == base.data_values_hash
        assert base.data_values_hash.startswith("sha256:")

    def test_the_text_hash_still_sees_the_trailing_zero(self, tmp_path):
        from proofhouse.adapters.csv_adapter import CSVAdapter
        base = CSVAdapter(_csv(tmp_path, "a.csv", BASE))
        other = CSVAdapter(_csv(tmp_path, "b.csv",
                                BASE.replace("0.274", "0.2740")))
        assert other.data_hash != base.data_hash

    @pytest.mark.parametrize("text", [
        pytest.param(BASE.replace("0.274", "0.275"), id="one-value"),
        pytest.param(BASE.replace("2024-01-03,0\n", ""), id="dropped-row"),
        pytest.param(BASE.replace("return", "ret"), id="header"),
        pytest.param(BASE.replace("2024-01-01", "2024-1-1"), id="date-text"),
    ])
    def test_different_values_new_hash(self, tmp_path, text):
        from proofhouse.adapters.csv_adapter import CSVAdapter
        base = CSVAdapter(_csv(tmp_path, "a.csv", BASE))
        other = CSVAdapter(_csv(tmp_path, "b.csv", text))
        assert other.data_values_hash != base.data_values_hash

    def test_digits_past_a_float_are_the_same_data(self, tmp_path):
        """The hash is of the data the run reads. CSVAdapter reads a float,
        so digits past what a float holds reach the artifact as the same
        number, and are the same data."""
        from proofhouse.adapters.csv_adapter import CSVAdapter
        a = CSVAdapter(_csv(tmp_path, "a.csv", BASE))
        b = CSVAdapter(_csv(tmp_path, "b.csv", BASE.replace(
            "0.274", "0.27400000000000000000000001")))
        assert a.load_returns() == b.load_returns()
        assert a.data_values_hash == b.data_values_hash

    def test_paired_scores_adapter_has_it_too(self):
        """Of the items it loads, by the runner's one definition."""
        from proofhouse.adapters.paired_scores import PairedScoresAdapter
        from proofhouse.adapters.values import loaded_values_hash
        path = _packaged_data_path("examples", "prompts", "test_scores.csv")
        adapter = PairedScoresAdapter(path)
        assert adapter.data_values_hash.startswith("sha256:")
        assert adapter.data_values_hash == loaded_values_hash(
            adapter.load_returns())


def _trailing_zero_copy(source, dest):
    with open(source) as fh:
        lines = fh.read().splitlines()
    out = [lines[0]] + ["{},{}0".format(*line.split(",")) for line in lines[1:]]
    with open(dest, "w") as fh:
        fh.write("\n".join(out) + "\n")
    return dest


class TestTheValuesHashIsRecordedAndCompared:

    def test_eval_row_and_manifest_carry_it(self, proj):
        from proofhouse.adapters.csv_adapter import CSVAdapter
        proj.register("H-A", ["V-1"])
        run = proj.eval("H-A")
        row = proj.rows()[-1]
        expected = CSVAdapter(proj.data_a).data_values_hash
        assert row["data_values_hash"] == expected
        assert run.manifest["data_values_hash"] == expected
        with open(os.path.join(proj.manifests, run.run_id + ".yaml")) as fh:
            assert yaml.safe_load(fh)["data_values_hash"] == expected
        assert proj.cli("verify").exit_code == 0

    def test_failed_row_carries_it(self, proj):
        _fail_once(proj, "score_type")
        from proofhouse.adapters.csv_adapter import CSVAdapter
        assert _failed_rows(proj)[0]["data_values_hash"] == \
            CSVAdapter(proj.data_a).data_values_hash

    def test_a_custom_adapter_without_one_still_works(self, proj):
        """The runner hashes the data it was given; the adapter needs no
        attribute."""
        from proofhouse.adapters.values import loaded_values_hash
        proj.register("H-A", ["V-1"])
        data = [("2024-01-0{}".format(i), 0.001 * i) for i in range(1, 9)]

        class Plain:
            data_hash = "sha256:" + "1" * 64

            def load_returns(self):
                return list(data)

        run = _run(proj, "H-A", Plain())
        assert proj.rows()[-1]["data_values_hash"] == \
            loaded_values_hash(data)
        assert run.manifest["data_values_hash"] == loaded_values_hash(data)
        assert proj.cli("verify").exit_code == 0

    def test_data_of_a_type_it_cannot_hash_records_none(self, proj):
        """Data of a type the canonical form does not handle, from an
        adapter with no attribute: no values hash, and the run works."""
        proj.register("H-A", ["V-1"])

        class Rows:
            def __init__(self, rows):
                self.rows = rows

            def __iter__(self):
                return iter(self.rows)

        class Plain:
            data_hash = "sha256:" + "1" * 64

            def load_returns(self):
                return Rows([("2024-01-0{}".format(i), 0.001 * i)
                             for i in range(1, 9)])

        run = _run(proj, "H-A", Plain())
        assert "data_values_hash" not in proj.rows()[-1]
        assert "data_values_hash" not in run.manifest
        assert proj.cli("verify").exit_code == 0

    def test_successor_on_a_trailing_zero_copy_is_refused(self, proj):
        """The end-to-end case: a fresh block name and the same numbers
        typed with a trailing zero."""
        from proofhouse.adapters.csv_adapter import CSVAdapter
        from proofhouse.core.lineage import RemeasureRefused
        proj.register("H-P", ["V-1"])
        parent_run = proj.eval("H-P")
        proj.gate("H-P", parent_run.run_id)
        proj.amend("H-P", "H-P2", ["V-2"])

        copy_path = _trailing_zero_copy(
            proj.data_a, os.path.join(proj.dir, "copy.csv"))
        assert CSVAdapter(copy_path).data_hash != \
            CSVAdapter(proj.data_a).data_hash
        rows_before = proj.rows()
        manifests_before = proj.manifest_files()
        with pytest.raises(RemeasureRefused) as exc:
            proj.eval("H-P2", data=copy_path)
        message = str(exc.value)
        assert "H-P2" in message and parent_run.run_id in message
        assert CSVAdapter(copy_path).data_values_hash in message
        assert "Nothing was consumed or recorded" in message
        assert proj.spenders("V-2") == []
        assert proj.rows() == rows_before
        assert proj.manifest_files() == manifests_before

        # Different values on the fresh block still run.
        run = proj.eval("H-P2", data=proj.data_b)
        assert proj.rows()[-1]["run_id"] == run.run_id

    def test_old_rows_are_compared_on_the_text_hash_only(self):
        from proofhouse.core.lineage import same_data_rows
        old = {"kind": "eval", "run_id": "R-1", "data_hash": "sha256:t"}
        assert same_data_rows([old], "sha256:t", "sha256:v") == [old]
        assert same_data_rows([old], "sha256:x", "sha256:v") == []
        new = dict(old, data_values_hash="sha256:v")
        assert same_data_rows([new], "sha256:x", "sha256:v") == [new]
        assert same_data_rows([new], "sha256:x", None) == []

    def test_verify_warns_on_the_same_values_by_unrelated_entries(self,
                                                                 proj):
        copy_path = _trailing_zero_copy(
            proj.data_a, os.path.join(proj.dir, "copy.csv"))
        proj.register("H-A", ["V-1"])
        proj.eval("H-A")
        proj.register("H-B", ["V-2"])
        proj.eval("H-B", data=copy_path)
        result = proj.cli("verify")
        assert result.exit_code == 0, result.output
        lines = [l for l in result.output.splitlines()
                 if "[data]" in l and "same data" in l]
        assert len(lines) == 1, result.output
        assert "values" in lines[0]


def _held_block(block_id, start, end, segment="V", sources=("feed",)):
    return {"id": block_id, "start": start, "end": end, "segment": segment,
            "data_complete": True, "completed_at": end,
            "sources": list(sources), "seams": []}


def _block_overlap_warnings(blocks):
    from proofhouse.core.blocks import BlockRegistry
    from proofhouse.core.verify import verify_all
    registry = BlockRegistry()
    for block in blocks:
        registry.add_block(block)
    _, findings = verify_all(block_registry=registry)
    return [f for f in findings
            if f.check == "blocks" and "overlap" in f.message]


class TestVerifyWarnsOnOverlappingHeldBackBlocks:

    def test_overlapping_blocks_with_a_shared_source_warn(self):
        found = _block_overlap_warnings([
            _held_block("A", "2025-07-01", "2025-08-31"),
            _held_block("B", "2025-08-15T00:00:00Z", "2025-09-30",
                        segment="R", sources=("other", "feed")),
        ])
        assert len(found) == 1
        assert found[0].severity == "warning"
        assert "A" in found[0].message and "B" in found[0].message
        assert "feed" in found[0].message

    def test_consecutive_blocks_do_not_warn(self):
        assert _block_overlap_warnings([
            _held_block("A", "2025-06-25", "2025-07-25"),
            _held_block("B", "2025-07-25T00:00:00Z", "2025-08-25"),
        ]) == []

    def test_different_sources_do_not_warn(self):
        assert _block_overlap_warnings([
            _held_block("A", "2025-07-01", "2025-08-31"),
            _held_block("B", "2025-07-01", "2025-08-31", sources=("x",)),
        ]) == []

    def test_an_exploration_block_does_not_warn(self):
        assert _block_overlap_warnings([
            _held_block("A", "2025-07-01", "2025-08-31"),
            _held_block("B", "2025-07-01", "2025-08-31", segment="E"),
        ]) == []


# ---------------------------------------------------------------------------
# Hardening found while reviewing the five fixes
# ---------------------------------------------------------------------------

EXITING_ARTIFACT = '''
import sys

from proofhouse.eval.stats import panel_ic
from proofhouse.eval.types import Diagnostics, ScoredResult


def run(data, parameters):
    returns = [r for _, r in data]
    if sum(returns) < 1000:
        sys.exit(0)        # leaves quietly instead of raising
    return list(returns), list(returns)


def score_fn(predictions, outcomes, trial_count):
    scored = ScoredResult(statistic="panel_ic",
                          value=panel_ic(predictions, outcomes),
                          trial_count=trial_count)
    return scored, Diagnostics()
'''


class TestARunThatStopsWithoutRaisingIsRecorded:

    def test_an_artifact_that_exits_leaves_a_failed_row(self, proj):
        from proofhouse.adapters.csv_adapter import CSVAdapter
        from proofhouse.core.artifact_pin import create_implementation_pin
        try:
            from tests.test_scoring_pin_and_single_eval import _entry
        except ImportError:  # pragma: no cover
            from test_scoring_pin_and_single_eval import _entry
        path = os.path.join(proj.dir, "exiting.py")
        with open(path, "w") as fh:
            fh.write(EXITING_ARTIFACT)
        proj.registry().register(
            _entry("H-X", create_implementation_pin(path), ["V-1"]))
        with pytest.raises(SystemExit):
            _run(proj, "H-X", CSVAdapter(proj.data_a))
        failed = _failed_rows(proj)
        assert len(failed) == 1
        assert failed[0]["registry_ref"] == "H-X"
        assert failed[0]["outcome"].startswith("failed: SystemExit")
        assert proj.spenders("V-1") == ["H-X"]


class TestARefusalPartWayThroughSpendingBlocks:

    def test_a_block_spent_before_the_refusal_is_on_record(self, proj):
        """An entry names two blocks. The second is spent by another entry
        between registration and the run, so marking it spent is refused
        after the first was already marked. Either nothing is spent, or the
        run is on record as failed."""
        from proofhouse.adapters.csv_adapter import CSVAdapter
        proj.register("H-TWO", ["V-1", "V-2"])
        proj.register("H-ONE", ["V-2"])
        proj.eval("H-ONE", data=proj.data_b)
        with pytest.raises(Exception):
            _run(proj, "H-TWO", CSVAdapter(proj.data_a))
        failed = [r for r in _failed_rows(proj)
                  if r["registry_ref"] == "H-TWO"]
        if "H-TWO" in proj.spenders("V-1"):
            assert len(failed) == 1
            assert failed[0]["blocks_touched"] == ["V-1"]
        else:
            assert failed == []


class TestRegisterChecksAnEditedParent:

    def test_a_successor_of_an_edited_parent_is_refused(self, proj):
        proj.register("H-P", ["V-1"])

        def flip(entry):
            entry["signal"]["parameters"]["polarity"] = -1

        _edit_stored_entry(proj.dir, flip, entry_id="H-P")
        with pytest.raises(EntryEdited) as exc:
            proj.register("H-S", ["V-2"], depends_on=["H-P"])
        assert "H-P" in str(exc.value)
        assert not os.path.exists(_entry_path(proj.dir, "H-S"))

    def test_an_unedited_parent_registers_as_before(self, proj):
        proj.register("H-P", ["V-1"])
        proj.register("H-S", ["V-2"], depends_on=["H-P"])
        assert os.path.exists(_entry_path(proj.dir, "H-S"))


class TestASuccessorsReportShowsItsParentsFailedRuns:

    def test_the_parents_failed_run_is_in_the_successors_memo(self, proj):
        from proofhouse.adapters.csv_adapter import CSVAdapter
        bad = _crashing_entry(proj)
        with pytest.raises(RuntimeError):
            _run(proj, "H-C", CSVAdapter(bad))
        failed_id = _failed_rows(proj)[0]["run_id"]
        proj.amend("H-C", "H-C2", [])
        result = _run(proj, "H-C2", CSVAdapter(proj.data_a))
        proj.gate("H-C2", result.run_id)
        memo = proj.cli("report", "H-C2").output
        assert "failed runs:" in memo
        assert failed_id in memo
        assert "H-C" in memo.split("failed runs:")[1].splitlines()[0]
