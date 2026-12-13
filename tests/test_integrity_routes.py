# tests/test_integrity_routes.py — six routes an outside test found still open
"""
After the five December fixes, an outside-user test found routes that
still got through. Each section starts with the test that reproduces one.

  A. An entry edited and re-hashed after a fill, an eval or a gate.
  B. The values hash was of the file's cells, not of the data the run reads.
  C. `explore --kind <other>` promised a link it does not make.
  D. A run that failed after spending a block printed REFUSED, or nothing.
  E. A killed run followed by a normal run left no warning.
  F. A successor's memo did not say it was a successor.
"""

import copy
import decimal
import io
import json
import os

import pytest
import yaml
from click.testing import CliRunner

from proofhouse.adapters.csv_adapter import CSVAdapter
from proofhouse.adapters.values import canonical_values, loaded_values_hash
from proofhouse.chain.chain import build_chain
from proofhouse.chain.hashing import content_hash
from proofhouse.cli.main import cli
from proofhouse.core.lineage import RemeasureRefused
from proofhouse.core.registry import Registry

try:
    from tests.test_remeasure_refused import Proj
    from tests.test_scoring_pin_and_single_eval import _block, _entry
except ImportError:  # pragma: no cover - import style depends on rootdir
    from test_remeasure_refused import Proj
    from test_scoring_pin_and_single_eval import _block, _entry


ENTRY_ID = "H-2026-DEMO"
PROMPT_ID = "H-2026-PROMPT"
FIXTURES = os.path.join(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__))), "fixtures")


def _ph(*args):
    return CliRunner().invoke(cli, list(args))


def _load_script(path, name):
    import importlib.util
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _entry_path(root, entry_id=ENTRY_ID):
    return os.path.join(str(root), ".proofhouse", "registry",
                        "{}.yaml".format(entry_id))


def _rehash_stored_entry(root, change, entry_id=ENTRY_ID):
    """Edit the stored entry file AND rebuild its hash, as the registry
    writes it. The entry is last in the chain, so the chain still
    verifies."""
    path = _entry_path(root, entry_id)
    with open(path) as fh:
        entry = yaml.safe_load(fh)
    change(entry)
    entry.pop("hash", None)
    entry["hash"] = content_hash(entry)
    with open(path, "w") as fh:
        yaml.dump(entry, fh, default_flow_style=False, sort_keys=True,
                  allow_unicode=True)
    return entry["hash"]


def _broaden(entry):
    entry["pass_licenses"] = "Deploy it with real money."
    entry["pass_does_not_establish"] = "Nothing; it is established."


def _errors(result):
    return [l for l in result.output.splitlines() if l.startswith("  ERROR")]


def _quickstart(tmp_path, monkeypatch, capsys, threshold=None, fill=True,
                gate=True):
    """The README's quick start. With `threshold`, the demo's literal is
    replaced so that the honest verdict passes."""
    monkeypatch.chdir(str(tmp_path))
    assert _ph("init").exit_code == 0
    assert _ph("demo").exit_code == 0
    if threshold is not None:
        text = (tmp_path / "hypothesis.yaml").read_text()
        assert 'literal: "0.05"' in text
        (tmp_path / "hypothesis.yaml").write_text(
            text.replace('literal: "0.05"', 'literal: "{}"'.format(threshold)))
    assert _ph("blocks", "add", "block.yaml").exit_code == 0
    assert _ph("explore", "--universe", "demo").exit_code == 0
    result = _ph("register", "hypothesis.yaml")
    assert result.exit_code == 0, result.output
    if fill:
        assert _ph("fill", ENTRY_ID, "power_check").exit_code == 0
    script = _load_script(str(tmp_path / "run_eval.py"), "qs_routes")
    assert script.main() == 0
    capsys.readouterr()
    if gate:
        result = _ph("gate", ENTRY_ID)
        assert "verdict:" in result.output, result.output
    return tmp_path


def _prompts(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(str(tmp_path))
    assert _ph("init").exit_code == 0
    assert _ph("demo", "--example", "prompts").exit_code == 0
    for block_file in ("dev_block.yaml", "test_block.yaml"):
        assert _ph("blocks", "add", block_file).exit_code == 0
    for name in ("B1", "B2", "B3"):
        assert _ph("explore", "--universe", "prompts", "--blocks-touched",
                   "prompts-dev-2026-10", "--outcome", name).exit_code == 0
    assert _ph("register", "hypothesis.yaml").exit_code == 0
    assert _ph("fill", PROMPT_ID, "power_check").exit_code == 0
    script = _load_script(str(tmp_path / "run_eval.py"), "pr_routes")
    assert script.main() == 0
    out = capsys.readouterr().out
    assert "paired_t = 2.6587" in out
    result = _ph("gate", PROMPT_ID)
    assert result.exit_code == 0 and "verdict: PASS" in result.output
    return tmp_path


@pytest.fixture
def proj():
    p = Proj()
    yield p
    p.cleanup()


# ---------------------------------------------------------------------------
# A. An entry edited and re-hashed after a fill, an eval or a gate
# ---------------------------------------------------------------------------

class TestEditAndRehashAfterARecord:

    def test_broadened_licenses_after_a_pass_are_refused(
            self, tmp_path, monkeypatch, capsys):
        """The reproduction: an honest PASS, then the stored entry's
        licences rewritten and its hash rebuilt."""
        root = _quickstart(tmp_path, monkeypatch, capsys, threshold="-0.5")
        assert "verdict: PASS" in _ph("report", ENTRY_ID).output
        _rehash_stored_entry(root, _broaden)
        assert Registry(os.path.join(str(root), ".proofhouse",
                                     "registry")).verify()[0]

        for args in (("report", ENTRY_ID), ("gate", ENTRY_ID),
                     ("gate", ENTRY_ID, "--replay")):
            result = _ph(*args)
            assert result.exit_code == 1, result.output
            assert "Traceback" not in result.output
            assert len(result.output.strip().splitlines()) == 1, \
                result.output
            assert "changed after fill F-0001 was recorded" in result.output
            assert "even though its own hash matches" in result.output
            assert "proofhouse amend" in result.output
            assert "real money" not in result.output

        verified = _ph("verify")
        assert verified.exit_code == 1
        errors = _errors(verified)
        assert any("[versions] {}".format(ENTRY_ID) in l
                   and "fill F-0001" in l for l in errors), errors
        assert any("eval run" in l and "version control" in l
                   for l in errors), errors

    def test_without_fills_the_gate_row_names_the_old_version(
            self, tmp_path, monkeypatch, capsys):
        root = _quickstart(tmp_path, monkeypatch, capsys, threshold="-0.5",
                           fill=False)
        _rehash_stored_entry(root, _broaden)
        result = _ph("report", ENTRY_ID)
        assert result.exit_code == 1
        assert "recorded entry version" in result.output
        assert len(result.output.strip().splitlines()) == 1
        verified = _ph("verify")
        assert verified.exit_code == 1
        assert any("[versions]" in l and "eval run" in l
                   for l in _errors(verified))

    def test_report_library_refuses_another_version(self, proj):
        from proofhouse.core.report import ReportRefused, bind_verdict
        proj.register("H-A", ["V-1"])
        run = proj.eval("H-A")
        proj.gate("H-A", run.run_id)
        changed = proj.entry("H-A")
        changed["pass_licenses"] = "Broader words."
        changed["hash"] = content_hash(changed)
        with pytest.raises(ReportRefused) as exc:
            bind_verdict(changed, proj.ledger(), proj.manifests)
        assert "changed after the verdict was recorded" in str(exc.value)
        assert "\n" not in str(exc.value)
        # The stored entry itself still reads.
        bind_verdict(proj.entry("H-A"), proj.ledger(), proj.manifests)

    def test_an_edit_before_any_record_is_not_seen(self, proj):
        """The limit, stated in the README: an edit-and-rehash made before
        any fill, eval or gate was recorded leaves nothing to compare."""
        proj.register("H-A", ["V-1"])
        _rehash_stored_entry(proj.dir, _broaden, entry_id="H-A")
        run = proj.eval("H-A")
        proj.gate("H-A", run.run_id)
        result = proj.cli("verify")
        assert result.exit_code == 0, result.output
        assert "[versions]" not in result.output
        assert proj.cli("report", "H-A").exit_code == 0

    def test_clean_entries_verify(self, proj):
        proj.register("H-A", ["V-1"])
        proj.gate("H-A", proj.eval("H-A").run_id)
        result = proj.cli("verify")
        assert result.exit_code == 0 and "[versions]" not in result.output

    def test_quickstart_verifies_and_amend_still_works(
            self, tmp_path, monkeypatch, capsys):
        root = _quickstart(tmp_path, monkeypatch, capsys)
        verified = _ph("verify")
        assert verified.exit_code == 0, verified.output
        assert "0 error(s)" in verified.output
        assert "[versions]" not in verified.output

        with open(_entry_path(root)) as fh:
            successor = yaml.safe_load(fh)
        for key in ("hash", "prev"):
            successor.pop(key, None)
        successor["id"] = "H-2026-DEMO2"
        successor["depends_on"] = [ENTRY_ID]
        successor["validation_blocks"] = []
        successor["pass_licenses"] = "Different words."
        with open("succ.yaml", "w") as fh:
            yaml.safe_dump(successor, fh)
        result = _ph("amend", ENTRY_ID, "succ.yaml", "--rationale", "r",
                     "--impact", "i")
        assert result.exit_code == 0, result.output
        assert _ph("verify").exit_code == 0

    def test_prompts_example_verifies(self, tmp_path, monkeypatch, capsys):
        _prompts(tmp_path, monkeypatch, capsys)
        verified = _ph("verify")
        assert verified.exit_code == 0, verified.output
        assert "0 error(s)" in verified.output
        assert "[versions]" not in verified.output
        assert "left no ledger row" not in verified.output
        assert _ph("report", PROMPT_ID).exit_code == 0

    def test_a_fill_record_and_rows_without_hashes_are_not_checked(self):
        from proofhouse.core.versions import (changed_after_fill,
                                              rows_naming_other_versions)
        entry = {"id": "H-L", "schema_version": 1, "power_check": {
            "value": {"pending": True}}}
        entry["hash"] = content_hash(entry)
        legacy_fill = {"fill_id": "F-0001", "entry_id": "H-L",
                       "field": "power_check", "filled_value": "0.5"}
        assert changed_after_fill(entry, [legacy_fill]) is None
        rows = [{"run_id": "R-000001", "kind": "gate", "registry_ref": "H-L"},
                {"run_id": "R-000002", "kind": "eval", "registry_ref": "H-L"}]
        assert rows_naming_other_versions(entry, [legacy_fill], rows) == []

    def test_a_fill_crossing_a_second_still_composes(self, proj):
        """The fill command records the time the filled entry carries, so
        composing the stored entry with the record reproduces the recorded
        version."""
        from proofhouse.core.fill import FillLog
        from proofhouse.core.versions import composed_hash
        entry = _entry("H-P", proj.pin, ["V-1"])
        entry["power_check"] = {
            "inputs": {"effect_size": "0.5", "blocks": 3, "prior_trials": 1},
            "value": {"pending": True,
                      "fill_rule": "power(effect_size, blocks, prior_trials)"}}
        proj.registry().register(entry)
        assert proj.cli("fill", "H-P").exit_code == 0
        record = FillLog(os.path.join(proj.ph, "fills", "fills.jsonl")
                         ).for_entry("H-P")[0]
        assert composed_hash(proj.entry("H-P"), [record]) == \
            record["entry_hash_after"]


@pytest.mark.parametrize("fixture", sorted(
    f for f in os.listdir(FIXTURES) if f.endswith(".yaml")))
def test_new_checks_are_silent_on_older_records(tmp_path, fixture):
    """Records as older versions wrote them: rows with no entry_hash, a
    consumption record with no run count, a note with no count."""
    from proofhouse.core.blocks import BlockRegistry
    from proofhouse.core.ledger import Ledger
    from proofhouse.core.verify import verify_all
    with open(os.path.join(FIXTURES, fixture)) as fh:
        entry = yaml.safe_load(fh)
    entry.pop("registered_utc", None)
    entry["schema_version"] = 1
    registry_dir = os.path.join(str(tmp_path), "registry")
    os.makedirs(registry_dir)
    for record in build_chain([entry]):
        with open(os.path.join(registry_dir, record["id"] + ".yaml"),
                  "w") as fh:
            yaml.dump(record, fh, default_flow_style=False, sort_keys=True)
    blocks = BlockRegistry(path=os.path.join(str(tmp_path), "blocks.yaml"))
    blocks.add_block(_block("V-OLD"))
    blocks.consume_block("V-OLD", entry["id"])
    ledger = Ledger(os.path.join(str(tmp_path), "ledger.jsonl"))
    ledger.append_row(code_hash="c", data_hash="d", universe="u",
                      kind="eval", blocks_touched=["V-OLD"], stats_scored=[],
                      registry_ref=entry["id"], stage=2)
    ledger.append_row(code_hash="c", data_hash="d", universe="u",
                      kind="gate", blocks_touched=["V-OLD"], stats_scored=[],
                      registry_ref=entry["id"], outcome="pass")
    _, findings = verify_all(registry=Registry(registry_dir), ledger=ledger,
                             block_registry=blocks)
    assert not [f for f in findings if f.check == "versions"]
    assert not [f for f in findings if "left no ledger row" in f.message]


# ---------------------------------------------------------------------------
# B. The values hash is of what the run reads
# ---------------------------------------------------------------------------

def _rows(path):
    with open(path) as fh:
        lines = fh.read().splitlines()
    return lines[0], [line.split(",") for line in lines[1:]]


def _body(header, rows, eol="\n"):
    return eol.join([header] + rows) + eol


def _same_data(path):
    """Variants that give the artifact exactly the data `path` gives."""
    header, cells = _rows(path)
    rows = [",".join(c) for c in cells]
    with open(path) as fh:
        src = fh.read()
    return {
        "identical": src,
        "reordered": _body(header, list(reversed(rows))),
        "crlf": _body(header, rows, "\r\n"),
        "trailing-zero": _body(header, ["{},{}0".format(d, v)
                                        for d, v in cells]),
        "scientific": _body(header, ["{},{:e}".format(d, float(v))
                                     for d, v in cells]),
        "plus-sign": _body(header, ["{},{}".format(
            d, v if v.startswith("-") else "+" + v) for d, v in cells]),
        "spaces": _body(header, ["{} , {} ".format(d, v) for d, v in cells]),
        "quoted": _body('"date","return"', ['"{}","{}"'.format(d, v)
                                            for d, v in cells]),
        "blank-lines": src + "\n\n",
        "columns-swapped": _body("return,date", ["{},{}".format(v, d)
                                                 for d, v in cells]),
        "extra-column": _body(header + ",note", [r + ",x" for r in rows]),
        "trailing-commas": _body(header, [r + "," for r in rows]),
        # A zero is left as it is: digits after it are a new value.
        "past-double-precision": _body(header, [
            "{},{}{}".format(d, v, "" if float(v) == 0
                             else "00000000000000000001")
            for d, v in cells]),
    }


def _different_data(path):
    """Variants the values hash still tells apart: the stated limit."""
    header, cells = _rows(path)
    rows = [",".join(c) for c in cells]
    last_date, last_value = cells[-1]
    return {
        "one-value-changed": _body(header, rows[:-1] + ["{},{}".format(
            last_date, float(last_value) + 0.0001)]),
        "row-dropped": _body(header, rows[:-1]),
        "row-added": _body(header, rows + ["2024-02-01,0.001"]),
        "dates-typed-differently": _body(header, [
            "{},{}".format(d.replace("-", "/"), v) for d, v in cells]),
    }


def _write(proj, name, text):
    path = os.path.join(proj.dir, name + ".csv")
    with io.open(path, "w", newline="") as fh:
        fh.write(text)
    return path


def _measured_line(proj):
    proj.register("H-P", ["V-1"])
    run = proj.eval("H-P")
    proj.gate("H-P", run.run_id)
    proj.amend("H-P", "H-P2", ["V-2"])
    return run


SAME = ["identical", "reordered", "crlf", "trailing-zero", "scientific",
        "plus-sign", "spaces", "quoted", "blank-lines", "columns-swapped",
        "extra-column", "trailing-commas", "past-double-precision"]
DIFFERENT = ["one-value-changed", "row-dropped", "row-added",
             "dates-typed-differently"]


class TestTheValuesHashIsOfWhatTheRunReads:

    @pytest.mark.parametrize("variant", SAME)
    def test_the_same_data_is_refused_for_a_successor(self, proj, variant):
        parent_run = _measured_line(proj)
        path = _write(proj, variant, _same_data(proj.data_a)[variant])
        assert (canonical_values(CSVAdapter(path).load_returns())
                == canonical_values(CSVAdapter(proj.data_a).load_returns()))
        rows_before = proj.rows()
        with pytest.raises(RemeasureRefused) as exc:
            proj.eval("H-P2", data=path)
        assert parent_run.run_id in str(exc.value)
        assert proj.rows() == rows_before
        assert proj.spenders("V-2") == []

    @pytest.mark.parametrize("variant", DIFFERENT)
    def test_different_data_gets_a_new_hash(self, proj, variant):
        _measured_line(proj)
        path = _write(proj, variant, _different_data(proj.data_a)[variant])
        assert CSVAdapter(path).data_values_hash != \
            CSVAdapter(proj.data_a).data_values_hash
        run = proj.eval("H-P2", data=path)
        assert proj.rows()[-1]["run_id"] == run.run_id

    def test_an_adapter_reporting_its_own_hashes_is_refused(self, proj):
        """A custom adapter that reports a made-up data hash and no values
        hash, over the same data: the runner hashes the data itself."""
        parent_run = _measured_line(proj)

        class Forged(CSVAdapter):
            def __init__(self, path):
                CSVAdapter.__init__(self, path)
                self.data_hash = "sha256:" + "9" * 64
                self.data_values_hash = None

        from proofhouse.eval.runner import run_eval
        with pytest.raises(RemeasureRefused) as exc:
            run_eval(entry=proj.entry("H-P2"), adapter=Forged(proj.data_a),
                     block_registry=proj.blocks(), ledger=proj.ledger(),
                     stage=2, manifests_dir=proj.manifests,
                     registry=proj.registry())
        assert parent_run.run_id in str(exc.value)

    def test_the_adapter_attribute_is_the_runners_value(self, proj):
        proj.register("H-A", ["V-1"])
        run = proj.eval("H-A")
        adapter = CSVAdapter(proj.data_a)
        assert proj.rows()[-1]["data_values_hash"] == \
            adapter.data_values_hash == \
            loaded_values_hash(adapter.load_returns())
        assert run.manifest["data_values_hash"] == adapter.data_values_hash

    def test_an_adapter_value_is_used_only_for_data_it_cannot_hash(self):
        class Opaque:
            pass
        assert loaded_values_hash([Opaque()]) is None


class TestCanonicalValues:

    def test_numbers_in_one_form(self):
        h = loaded_values_hash
        assert h([1]) == h([1.0]) == h([decimal.Decimal("1.00")])
        assert h([0.1]) == h([decimal.Decimal("0.1")])
        assert h([-0.0]) == h([0.0]) == h([0])
        assert h([1e22]) == h([10 ** 22])
        assert h([0.1]) != h([0.2])

    def test_types_stay_distinct(self):
        h = loaded_values_hash
        assert h([None]) != h([0])
        assert h([True]) != h([1])
        assert h([False]) != h([0])
        assert h(["1"]) != h([1])

    def test_strings_stripped_dicts_sorted_rows_sorted(self):
        h = loaded_values_hash
        assert h([" a "]) == h(["a"])
        assert h([{"b": 1, "a": 2}]) == h([{"a": 2, "b": 1}])
        assert h([("x", 1), ("y", 2)]) == h([("y", 2), ("x", 1)])
        assert h([["x", 1]]) == h([("x", 1)])
        # Only the top level is sorted: inside a row, order is data.
        assert h([("x", (1, 2))]) != h([("x", (2, 1))])

    def test_unsupported_types(self):
        import datetime
        assert canonical_values([datetime.date(2024, 1, 1)]) is None
        assert loaded_values_hash({1: "a"}) is None
        assert loaded_values_hash(iter([1, 2])) is None


# ---------------------------------------------------------------------------
# C. explore --kind says what it does
# ---------------------------------------------------------------------------

class TestExploreKindNote:

    def test_default_kind_keeps_its_note(self, proj):
        out = proj.cli("explore", "-u", "u", "-b", "V-1").output
        assert "V-1 is a validation block: this run is now on record" in out

    @pytest.mark.parametrize("kind", ["maintenance", "eval", "gate"])
    def test_other_kinds_say_they_are_not_linked(self, proj, kind):
        result = proj.cli("explore", "-u", "u", "-k", kind, "-b", "V-1")
        assert result.exit_code == 0
        out = result.output
        assert "now on record as having touched it" not in out
        assert "logged as kind {}".format(kind) in out
        assert "will not link it to later validation runs" in out
        assert "default kind" in out
        if kind == "maintenance":
            assert "not counted as a trial" in out
        else:
            assert "not as an exploration trial" in out

    def test_what_is_linked_is_unchanged(self, proj):
        proj.cli("explore", "-u", "u", "-k", "maintenance", "-b", "V-1")
        proj.register("H-A", ["V-1"])
        proj.gate("H-A", proj.eval("H-A").run_id)
        assert "[exploration]" not in proj.cli("verify").output
        assert "explored:" not in proj.cli("report", "H-A").output


# ---------------------------------------------------------------------------
# D. A failed run says it was recorded
# ---------------------------------------------------------------------------

SCRIPTS = ["quickstart", "prompts", "template"]


def _script_project(tmp_path, monkeypatch, capsys, which):
    """A project ready for its eval script. Returns (script module, entry
    id)."""
    monkeypatch.chdir(str(tmp_path))
    assert _ph("init").exit_code == 0
    if which == "prompts":
        assert _ph("demo", "--example", "prompts").exit_code == 0
        for block_file in ("dev_block.yaml", "test_block.yaml"):
            assert _ph("blocks", "add", block_file).exit_code == 0
        entry_id, script = PROMPT_ID, "run_eval.py"
    else:
        assert _ph("demo").exit_code == 0
        assert _ph("blocks", "add", "block.yaml").exit_code == 0
        entry_id, script = ENTRY_ID, "run_eval.py"
        if which == "template":
            assert _ph("template", "eval-script", "--out",
                       "my_eval.py").exit_code == 0
            text = (tmp_path / "my_eval.py").read_text()
            text = text.replace('"FILL-entry-id"', '"{}"'.format(ENTRY_ID))
            text = text.replace('"FILL-data-file.csv"', '"returns.csv"')
            (tmp_path / "my_eval.py").write_text(text)
            script = "my_eval.py"
    assert _ph("register", "hypothesis.yaml").exit_code == 0
    capsys.readouterr()
    return _load_script(str(tmp_path / script), "s_" + which), entry_id


def _stop_with(monkeypatch, exc):
    import proofhouse.eval.runner as runner

    def stop(module, data, parameters):
        raise exc
    monkeypatch.setattr(runner, "_run_artifact", stop)


class TestAFailedRunSaysItWasRecorded:

    @pytest.mark.parametrize("which", SCRIPTS)
    def test_value_error_prints_failed_with_the_run_id(
            self, tmp_path, monkeypatch, capsys, which):
        script, _ = _script_project(tmp_path, monkeypatch, capsys, which)
        _stop_with(monkeypatch, ValueError("bad input"))
        assert script.main() == 1
        captured = capsys.readouterr()
        assert captured.out.startswith("FAILED: ")
        assert "REFUSED" not in captured.out
        assert "R-000001" in captured.out and "bad input" in captured.out
        assert ("recorded as failed run R-000001 and counted as one trial"
                in captured.err)

    @pytest.mark.parametrize("which", SCRIPTS)
    def test_sys_exit_is_not_silent(self, tmp_path, monkeypatch, capsys,
                                    which):
        script, _ = _script_project(tmp_path, monkeypatch, capsys, which)
        _stop_with(monkeypatch, SystemExit(0))
        assert script.main() == 1
        captured = capsys.readouterr()
        assert captured.out.startswith("FAILED: ")
        assert "SystemExit" in captured.out
        assert "failed run R-000001" in captured.err

    @pytest.mark.parametrize("which", SCRIPTS)
    def test_another_crash_keeps_its_traceback_and_the_line(
            self, tmp_path, monkeypatch, capsys, which):
        script, _ = _script_project(tmp_path, monkeypatch, capsys, which)
        _stop_with(monkeypatch, RuntimeError("my bug"))
        with pytest.raises(RuntimeError) as exc:
            script.main()
        assert exc.value.proofhouse_failed_run_id == "R-000001"
        assert "failed run R-000001" in capsys.readouterr().err

    @pytest.mark.parametrize("which", SCRIPTS)
    def test_a_refusal_that_recorded_nothing_still_says_refused(
            self, tmp_path, monkeypatch, capsys, which):
        script, _ = _script_project(tmp_path, monkeypatch, capsys, which)
        assert script.main() == 0
        capsys.readouterr()
        assert script.main() == 1
        captured = capsys.readouterr()
        assert captured.out.startswith("REFUSED: ")
        assert "failed run" not in captured.err

    def test_an_exception_that_takes_no_attributes(self, proj, monkeypatch,
                                                   capsys):
        proj.register("H-A", ["V-1"])
        # A built-in exception with no __dict__ cannot carry the attribute.
        _stop_with(monkeypatch, StopIteration())
        with pytest.raises(StopIteration):
            proj.eval("H-A")
        assert "failed run" in capsys.readouterr().err
        assert [r["kind"] for r in proj.rows()] == ["failed"]


# ---------------------------------------------------------------------------
# E. Runs that spend a block are counted
# ---------------------------------------------------------------------------

def _killed_run(proj, entry_id, block_id="V-1"):
    """What a process killed outright after marking the block spent
    leaves: the count went up, and no row was written."""
    proj.blocks().consume_block(block_id, entry_id, count_run=True)


def _run_count_warnings(proj):
    out = proj.cli("verify").output
    return [l for l in out.splitlines() if "left no ledger row" in l]


class TestRunsThatSpendABlockAreCounted:

    def test_a_killed_run_then_a_normal_run_warns(self, proj):
        proj.register("H-A", ["V-1"])
        _killed_run(proj, "H-A")
        run = proj.eval("H-A")
        proj.gate("H-A", run.run_id)
        assert proj.blocks().get_block("V-1")["consumed_by"][0]["runs"] == 2
        warnings = _run_count_warnings(proj)
        assert len(warnings) == 1, warnings
        assert "1 run(s) by H-A" in warnings[0]
        assert "killed outright" in warnings[0]
        assert "proofhouse blocks acknowledge V-1 H-A" in warnings[0]

    def test_acknowledging_clears_it_until_another_appears(self, proj):
        proj.register("H-A", ["V-1"])
        _killed_run(proj, "H-A")
        proj.eval("H-A")
        result = proj.cli("blocks", "acknowledge", "V-1", "H-A",
                          "--rationale", "a peek that was killed")
        assert result.exit_code == 0, result.output
        assert _run_count_warnings(proj) == []
        _killed_run(proj, "H-A")
        assert len(_run_count_warnings(proj)) == 1

    def test_normal_flows_do_not_warn(self, proj):
        proj.register("H-A", ["V-1"])
        run = proj.eval("H-A")
        proj.gate("H-A", run.run_id)
        proj.eval("H-A", kind="subperiod", parent_run_id=run.run_id)
        assert proj.blocks().get_block("V-1")["consumed_by"][0]["runs"] == 2
        assert _run_count_warnings(proj) == []

    def test_a_repaired_rerun_after_a_failed_row_does_not_warn(
            self, proj, monkeypatch):
        import proofhouse.eval.runner as runner
        proj.register("H-A", ["V-1"])
        original = runner._run_artifact

        def crash(module, data, parameters):
            raise RuntimeError("broken pipeline")
        monkeypatch.setattr(runner, "_run_artifact", crash)
        with pytest.raises(RuntimeError):
            proj.eval("H-A")
        monkeypatch.setattr(runner, "_run_artifact", original)
        proj.eval("H-A")
        assert _run_count_warnings(proj) == []

    def test_a_reserve_read_promoted_with_a_late_seam_acknowledgment(
            self, proj):
        from proofhouse.eval.runner import run_eval
        reserve = _block("R-1", segment="R")
        reserve["seams"] = ["2024-01-15"]
        proj.blocks().add_block(reserve)
        entry = _entry("H-R", proj.pin, ["R-1"])
        entry["seam_acknowledged"] = True
        proj.registry().register(entry)
        run_eval(entry=proj.entry("H-R"), adapter=CSVAdapter(proj.data_a),
                 block_registry=proj.blocks(), ledger=proj.ledger(), stage=2,
                 manifests_dir=proj.manifests, ledger_kind="maintenance",
                 registry=proj.registry())
        blocks = proj.blocks()
        blocks.acknowledge_consumption("R-1", "H-R", "read as reserve",
                                       "2026-12-13T00:00:00Z")
        blocks.promote_block("R-1", "V", acknowledge_prior_consumption=True,
                             rationale="the same entry validates on it")
        proj.eval("H-R")
        record = proj.blocks().get_block("R-1")["consumed_by"][0]
        assert record["runs"] == 1 and record["seam_acknowledged"]
        assert _run_count_warnings(proj) == []

    def test_quickstart_does_not_warn(self, tmp_path, monkeypatch, capsys):
        _quickstart(tmp_path, monkeypatch, capsys)
        assert "left no ledger row" not in _ph("verify").output

    def test_a_record_without_a_count_is_not_checked(self, proj):
        proj.register("H-A", ["V-1"])
        proj.blocks().consume_block("V-1", "H-A")      # no count
        proj.blocks().consume_block("V-1", "H-A")
        proj.ledger().append_row(
            code_hash="c", data_hash="d", universe="test-universe",
            kind="eval", blocks_touched=["V-1"], stats_scored=[],
            registry_ref="H-A", stage=2)
        assert "runs" not in proj.blocks().get_block("V-1")["consumed_by"][0]
        assert _run_count_warnings(proj) == []

    def test_a_direct_library_consumption_is_not_counted(self, proj):
        proj.register("H-A", ["V-1"])
        proj.blocks().consume_block("V-1", "H-A")
        assert "runs" not in proj.blocks().get_block("V-1")["consumed_by"][0]


# ---------------------------------------------------------------------------
# F. A successor's report says it is a successor
# ---------------------------------------------------------------------------

def _lineage_lines(memo):
    if "--- Lineage ---" not in memo:
        return []
    return memo.split("--- Lineage ---")[1].split("\n---")[0].splitlines()


class TestASuccessorsMemoShowsItsLine:

    def test_lowered_threshold_after_a_fail(self, proj):
        parent = _entry("H-P", proj.pin, ["V-1"])
        parent["gate"]["criteria"]["g1"]["threshold"] = {"literal": "1.5"}
        proj.registry().register(parent)
        parent_run = proj.eval("H-P")
        verdict, parent_gate = proj.gate("H-P", parent_run.run_id)
        assert not verdict.passed
        proj.amend("H-P", "H-P2", ["V-2"], threshold="-0.9")
        amendment = proj.amendments().for_entry("H-P")[0]
        run = proj.eval("H-P2", data=proj.data_b)
        proj.gate("H-P2", run.run_id)
        memo = proj.cli("report", "H-P2")
        assert memo.exit_code == 0, memo.output
        lines = _lineage_lines(memo.output)
        text = "\n".join(lines)
        assert "descends from 1 earlier entry" in text
        assert "H-P  FAIL (gate run {})".format(parent_gate) in text
        assert "H-P2  this memo" in text
        assert amendment["amendment_id"] in text
        assert "gate.criteria.g1.threshold.literal" in text
        assert "'1.5' -> '-0.9'" in text
        assert text.index("H-P  FAIL") < text.index("H-P2  this memo")

    def test_depends_on_without_an_amendment(self, proj):
        proj.register("H-P", ["V-1"])
        proj.register("H-S", ["V-2"], depends_on=["H-P"])
        run = proj.eval("H-S", data=proj.data_b)
        proj.gate("H-S", run.run_id)
        text = "\n".join(_lineage_lines(proj.cli("report", "H-S").output))
        assert "H-P  no verdict recorded" in text
        assert "registered with depends_on, no amendment record" in text

    def test_no_section_without_ancestors(self, proj):
        proj.register("H-A", ["V-1"])
        proj.gate("H-A", proj.eval("H-A").run_id)
        assert "Lineage" not in proj.cli("report", "H-A").output

    def test_older_schema_entries(self):
        from proofhouse.core.report import lineage_section
        parent = {"id": "H-OLD", "schema_version": 1}
        child = {"id": "H-NEW", "schema_version": 2,
                 "depends_on": ["H-OLD"], "hash": "sha256:x"}
        rows = [{"kind": "gate", "registry_ref": "H-OLD", "run_id": "R-1",
                 "outcome": "fail"}]
        records = [{"amendment_id": "A-0001", "entry_id": "H-OLD",
                    "entry_hash_after": "sha256:x",
                    "diff": [{"field": "gate", "before": "a" * 80,
                              "after": "b"}]}]
        section = lineage_section(child, [parent, child], rows, records)
        assert section[0]["id"] == "H-OLD" and section[0]["verdict"] == "FAIL"
        assert section[1]["steps"][0]["amendment_id"] == "A-0001"
        assert lineage_section(parent, [parent], rows, records) is None
        from proofhouse.core.report import _render_lineage
        rendered = "\n".join(_render_lineage(section))
        assert "..." in rendered and "a" * 80 not in rendered


class TestNothingLoadedHasNoValuesHash:
    """An adapter that returns nothing (the script reads its data some other
    way) must not make every such run 'the same data'."""

    @pytest.mark.parametrize("data", [None, [], (), {}])
    def test_empty_data_has_no_hash(self, data):
        from proofhouse.adapters.values import loaded_values_hash
        assert loaded_values_hash(data) is None

    def test_data_with_content_still_has_one(self):
        from proofhouse.adapters.values import loaded_values_hash
        assert loaded_values_hash([("2024-01-01", 0.1)]).startswith("sha256:")


class TestTheGateChecksTheHashOfTheEntryItIsGiven:
    """A library caller offered `run_gate` edited words carrying the hash
    of the honest entry. The gate took the hash on trust."""

    def _edited(self, root, honest_hash_claimed):
        from proofhouse.core.fill import FillLog, compose_filled_entry
        ph = os.path.join(str(root), ".proofhouse")
        registry = Registry(os.path.join(ph, "registry"))
        fills = FillLog(os.path.join(ph, "fills",
                                     "fills.jsonl")).for_entry(ENTRY_ID)
        stored = registry.get_entry(ENTRY_ID)
        honest = compose_filled_entry(stored, fills)
        edited = compose_filled_entry(stored, fills)
        edited["gate"]["criteria"]["g1"]["threshold"]["literal"] = "-0.5"
        edited["hash"] = (content_hash(honest) if honest_hash_claimed
                          else content_hash(edited))
        return stored, edited

    def _gate(self, root, stored, edited):
        from proofhouse.core.blocks import BlockRegistry
        from proofhouse.core.gate_run import run_gate
        from proofhouse.core.ledger import Ledger
        ph = os.path.join(str(root), ".proofhouse")
        ledger = Ledger(os.path.join(ph, "ledger", "ledger.jsonl"))
        source = [r for r in ledger.all_rows() if r["kind"] == "eval"][-1]
        return run_gate(
            edited, source["run_id"], ledger, os.path.join(ph, "manifests"),
            block_registry=BlockRegistry(
                path=os.path.join(ph, "blocks", "blocks.yaml")),
            registry=Registry(os.path.join(ph, "registry")),
            registered_entry_hash=stored["hash"])

    def test_edited_words_under_the_honest_hash_are_refused(
            self, tmp_path, monkeypatch, capsys):
        from proofhouse.core.gate_run import ProvenanceRefused
        root = _quickstart(tmp_path, monkeypatch, capsys, gate=False)
        stored, edited = self._edited(root, honest_hash_claimed=True)
        before = (tmp_path / ".proofhouse" / "ledger"
                  / "ledger.jsonl").read_text()
        with pytest.raises(ProvenanceRefused) as exc:
            self._gate(root, stored, edited)
        assert "does not match its own hash" in str(exc.value)
        assert (tmp_path / ".proofhouse" / "ledger"
                / "ledger.jsonl").read_text() == before

    def test_edited_words_under_their_own_hash_are_a_verify_error(
            self, tmp_path, monkeypatch, capsys):
        root = _quickstart(tmp_path, monkeypatch, capsys, gate=False)
        stored, edited = self._edited(root, honest_hash_claimed=False)
        self._gate(root, stored, edited)
        verified = _ph("verify")
        assert verified.exit_code == 1
        assert _errors(verified)
        assert _ph("report", ENTRY_ID).exit_code == 1

    def test_the_command_still_gates(self, tmp_path, monkeypatch, capsys):
        root = _quickstart(tmp_path, monkeypatch, capsys)
        assert _ph("gate", ENTRY_ID, "--replay").exit_code in (0, 1)
        assert not _errors(_ph("verify"))
