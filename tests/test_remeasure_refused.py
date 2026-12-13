# tests/test_remeasure_refused.py — BACKLOG D-14
"""
Found by the 2026-12-01 stranger-agent test.

A parent entry was evaluated at stage 2 on its validation block and gated
PASS. It was then amended to a successor with a lowered threshold and
`validation_blocks: []`, which is what the amend refusal tells you to do.
The successor then ran a stage-2 eval on the same data file, and `gate`
rendered a decision-grade PASS. `verify` stayed at 0 errors and `report`
said BOUND. The runner only checked the blocks an entry declared, so an
entry declaring none was checked against nothing.

What these tests pin:

  * a blockless entry whose line of descent has already measured data cannot
    run a stage-2 eval or be gated, and the refusal comes before anything is
    consumed or written;
  * a stage-2 eval recording the same data hash as an ancestor's stage-2
    eval is refused even under a fresh block name, and the block stays
    unspent;
  * the whole line of descent counts where the registry can be reached, and
    the direct parents count where it cannot;
  * the honest paths are untouched: repair and re-run, subperiod runs,
    `gate --replay`, stage-1 screening, a parentless blockless entry, and a
    successor on a fresh block with different data;
  * `verify` warns on records of the old pattern that already exist, and
    says nothing new about a clean registry;
  * `report` says when a verdict's evaluation spent no block.
"""

import copy
import os
import shutil
import tempfile

import pytest
import yaml
from click.testing import CliRunner

from proofhouse.adapters.csv_adapter import CSVAdapter
from proofhouse.cli.main import cli
from proofhouse.core.amend import AmendmentLog, file_amendment
from proofhouse.core.artifact_pin import create_implementation_pin
from proofhouse.core.blocks import BlockRegistry
from proofhouse.core.ledger import Ledger
from proofhouse.core.registry import Registry
from proofhouse.eval.runner import run_eval

try:
    from tests.test_scoring_pin_and_single_eval import _block, _entry
except ImportError:  # pragma: no cover - import style depends on rootdir
    from test_scoring_pin_and_single_eval import _block, _entry


ARTIFACT = '''
from proofhouse.eval.stats import panel_ic
from proofhouse.eval.types import Diagnostics, ScoredResult


def run(data, parameters):
    returns = [r for _, r in data]
    return list(returns), list(returns)


def score_fn(predictions, outcomes, trial_count):
    scored = ScoredResult(statistic="panel_ic",
                          value=panel_ic(predictions, outcomes),
                          trial_count=trial_count)
    return scored, Diagnostics()
'''


def _write_csv(path, offset):
    with open(path, "w") as f:
        f.write("date,return\n")
        for i in range(20):
            f.write("2024-01-{:02d},{}\n".format(
                i + 1, round(0.001 * i - 0.01 + offset, 6)))


class Proj:
    """A real project directory the CLI can run in.

    Two data files with different contents (so two different data hashes),
    two V blocks, an S1 block, and one pinned artifact that carries its
    score function.
    """

    def __init__(self):
        self.dir = tempfile.mkdtemp()
        self.ph = os.path.join(self.dir, ".proofhouse")
        for sub in ("registry", "ledger", "manifests", "blocks", "fills",
                    "amendments", "rejected"):
            os.makedirs(os.path.join(self.ph, sub), exist_ok=True)

        self.artifact = os.path.join(self.dir, "strategy.py")
        with open(self.artifact, "w") as f:
            f.write(ARTIFACT)
        self.pin = create_implementation_pin(self.artifact)

        self.data_a = os.path.join(self.dir, "data_a.csv")
        self.data_b = os.path.join(self.dir, "data_b.csv")
        _write_csv(self.data_a, 0.0)
        _write_csv(self.data_b, 0.0003)

        blocks = self.blocks()
        blocks.add_block(_block("V-1"))
        blocks.add_block(_block("V-2"))
        blocks.add_block(_block("V-3"))
        blocks.add_block(_block("S-1", segment="S1"))
        self.manifests = os.path.join(self.ph, "manifests")

    # Fresh objects each time, read off disk, the way the CLI sees them.
    def blocks(self):
        return BlockRegistry(path=os.path.join(self.ph, "blocks", "blocks.yaml"))

    def ledger(self):
        return Ledger(os.path.join(self.ph, "ledger", "ledger.jsonl"))

    def registry(self):
        return Registry(os.path.join(self.ph, "registry"),
                        block_registry=self.blocks())

    def amendments(self):
        return AmendmentLog(os.path.join(self.ph, "amendments",
                                         "amendments.jsonl"))

    def entry(self, entry_id):
        return self.registry().get_entry(entry_id)

    def register(self, entry_id, blocks, depends_on=()):
        return self.registry().register(
            _entry(entry_id, self.pin, blocks, depends_on))

    def amend(self, parent_id, successor_id, blocks, threshold="0.00"):
        """The stranger's move: copy the parent, lower the threshold."""
        parent = self.entry(parent_id)
        successor = {k: copy.deepcopy(v) for k, v in parent.items()
                     if k not in ("hash", "prev")}
        successor["id"] = successor_id
        successor["depends_on"] = [parent_id]
        successor["validation_blocks"] = list(blocks)
        successor["gate"]["criteria"]["g1"]["threshold"] = {
            "literal": threshold}
        rows = self.ledger().all_rows()
        registered, _ = file_amendment(
            self.registry(), self.amendments(), parent_id, successor,
            rationale="saw the number", impact="none",
            ledger_anchor=rows[-1]["run_id"] if rows else None)
        return registered

    def eval(self, entry_id, data=None, stage=2, registry=True,
             kind="eval", parent_run_id=None):
        kwargs = {}
        if registry:
            kwargs["registry"] = self.registry()
        return run_eval(entry=self.entry(entry_id),
                        adapter=CSVAdapter(data or self.data_a),
                        block_registry=self.blocks(), ledger=self.ledger(),
                        stage=stage, manifests_dir=self.manifests,
                        ledger_kind=kind, parent_run_id=parent_run_id,
                        **kwargs)

    def gate(self, entry_id, source_run, registry=True, kind="gate"):
        from proofhouse.core.gate_run import run_gate
        kwargs = {}
        if registry:
            kwargs["registry"] = self.registry()
        return run_gate(self.entry(entry_id), source_run, self.ledger(),
                        self.manifests,
                        amendments=self.amendments().for_entry(entry_id),
                        block_registry=self.blocks(), kind=kind, **kwargs)

    def spenders(self, block_id):
        return [c["entry_id"] for c in
                self.blocks().get_block(block_id).get("consumed_by", [])]

    def rows(self):
        return self.ledger().all_rows()

    def manifest_files(self):
        return sorted(os.listdir(self.manifests))

    def cli(self, *args):
        old = os.getcwd()
        os.chdir(self.dir)
        try:
            return CliRunner().invoke(cli, list(args))
        finally:
            os.chdir(old)

    def cleanup(self):
        shutil.rmtree(self.dir, ignore_errors=True)


@pytest.fixture
def proj():
    p = Proj()
    yield p
    p.cleanup()


def _measured_parent(p, parent="H-P", block="V-1"):
    """A parent evaluated at stage 2 on its V block and gated."""
    p.register(parent, [block])
    run = p.eval(parent)
    p.gate(parent, run.run_id)
    return run


# ---------------------------------------------------------------------------
# A. Refusals
# ---------------------------------------------------------------------------

class TestTheStrangersSequence:

    def test_blockless_successor_cannot_remeasure_or_gate(self, proj):
        """End to end, through the CLI where the stranger used it."""
        entry = _entry("H-P", proj.pin, ["V-1"])
        path = os.path.join(proj.dir, "hypothesis.yaml")
        with open(path, "w") as f:
            yaml.safe_dump(entry, f)
        assert proj.cli("register", path).exit_code == 0

        parent_run = proj.eval("H-P", registry=False)
        gated = proj.cli("gate", "H-P")
        assert gated.exit_code == 0, gated.output
        assert "verdict: PASS" in gated.output

        successor = copy.deepcopy(entry)
        successor["id"] = "H-P2"
        successor["depends_on"] = ["H-P"]
        successor["validation_blocks"] = []
        successor["gate"]["criteria"]["g1"]["threshold"] = {"literal": "0.00"}
        spath = os.path.join(proj.dir, "successor.yaml")
        with open(spath, "w") as f:
            yaml.safe_dump(successor, f)
        amended = proj.cli("amend", "H-P", spath, "--rationale", "lower it",
                           "--impact", "none")
        assert amended.exit_code == 0, amended.output

        rows_before = proj.rows()
        manifests_before = proj.manifest_files()

        # The stranger's eval script did not pass the registry; the direct
        # parent is enough to refuse.
        with pytest.raises(ValueError) as exc:
            proj.eval("H-P2", registry=False)
        message = str(exc.value)
        assert "H-P2 declares no validation block" in message
        assert "H-P" in message and parent_run.run_id in message
        assert "Nothing was consumed or recorded" in message

        assert proj.rows() == rows_before
        assert proj.manifest_files() == manifests_before

        # And the gate has nothing to stand on: no eval row of its own.
        refused = proj.cli("gate", "H-P2")
        assert refused.exit_code != 0
        assert proj.rows() == rows_before

        # The gate refuses on its own too, given an eval row it did not
        # earn. Pointing it at the parent's run is refused as before.
        pointed = proj.cli("gate", "H-P2", "--source-run", parent_run.run_id)
        assert pointed.exit_code != 0
        assert proj.rows() == rows_before

    def test_gate_refuses_a_blockless_successor_with_an_eval_row(self, proj,
                                                                 monkeypatch):
        """If such an eval row exists (an older tool wrote it), the gate
        still refuses, from the CLI and from the library."""
        _measured_parent(proj)
        proj.amend("H-P", "H-P2", [])

        from proofhouse.core import lineage
        monkeypatch.setattr(lineage, "refuse_remeasure",
                            lambda *a, **k: None)
        old_run = proj.eval("H-P2")
        monkeypatch.undo()

        rows_before = proj.rows()
        result = proj.cli("gate", "H-P2")
        assert result.exit_code != 0
        assert "H-P2 declares no validation block" in result.output
        assert "No verdict was rendered or recorded" in result.output
        assert proj.rows() == rows_before

        with pytest.raises(ValueError) as exc:
            proj.gate("H-P2", old_run.run_id, registry=False)
        assert "declares no validation block" in str(exc.value)
        assert proj.rows() == rows_before


class TestSameDataUnderANewBlockName:

    def test_refused_and_the_fresh_block_stays_unspent(self, proj):
        parent_run = _measured_parent(proj)
        proj.amend("H-P", "H-P2", ["V-2"])
        rows_before = proj.rows()
        manifests_before = proj.manifest_files()

        with pytest.raises(ValueError) as exc:
            proj.eval("H-P2")            # same data file as the parent

        message = str(exc.value)
        assert "same data" in message
        assert parent_run.run_id in message
        assert "V-2" in message
        assert proj.spenders("V-2") == []
        assert proj.rows() == rows_before
        assert proj.manifest_files() == manifests_before

    def test_fresh_block_and_different_data_still_runs_and_gates(self, proj):
        _measured_parent(proj)
        proj.amend("H-P", "H-P2", ["V-2"])
        run = proj.eval("H-P2", data=proj.data_b)
        verdict, _ = proj.gate("H-P2", run.run_id)
        assert verdict.passed
        assert proj.spenders("V-2") == ["H-P2"]


class TestFullLineage:

    def test_grandparent_measured_parent_never_run_child_refused(self, proj):
        _measured_parent(proj, "H-G")
        proj.amend("H-G", "H-P", [])
        proj.amend("H-P", "H-C", [], threshold="0.01")
        with pytest.raises(ValueError) as exc:
            proj.eval("H-C")
        assert "H-G" in str(exc.value)

    def test_grandparent_same_data_under_a_fresh_block_refused(self, proj):
        _measured_parent(proj, "H-G")
        proj.amend("H-G", "H-P", [])
        proj.amend("H-P", "H-C", ["V-2"], threshold="0.01")
        with pytest.raises(ValueError):
            proj.eval("H-C")
        assert proj.spenders("V-2") == []

    def test_library_call_without_registry_still_catches_direct_parent(
            self, proj):
        _measured_parent(proj)
        proj.amend("H-P", "H-P2", [])
        with pytest.raises(ValueError):
            proj.eval("H-P2", registry=False)

    def test_inherited_contamination_is_checked_with_the_registry(self, proj):
        """run_eval called check_contamination without the registry, so the
        transitive branch never ran."""
        proj.register("H-P", [])
        ledger = proj.ledger()
        ledger.append_row(code_hash="c", data_hash="d", universe="test-universe",
                          kind="eval", blocks_touched=["V-1"],
                          stats_scored=["panel_ic"], registry_ref="H-P",
                          stage=1, segment="V")
        proj.amend("H-P", "H-P2", ["V-2"])
        with pytest.raises(ValueError) as exc:
            proj.eval("H-P2", data=proj.data_b)
        assert "inherits contamination" in str(exc.value)
        assert proj.spenders("V-2") == []


class TestHonestPathsStillWork:

    def test_parentless_blockless_entry_runs_and_gates(self, proj):
        proj.register("H-SOLO", [])
        run = proj.eval("H-SOLO")
        verdict, _ = proj.gate("H-SOLO", run.run_id)
        assert verdict.passed

    def test_repair_and_rerun_by_the_same_entry(self, proj):
        proj.register("H-E", ["V-1"])
        entry = proj.entry("H-E")

        def broken(predictions, outcomes, trial_count):
            raise RuntimeError("scoring pipeline broke")

        with pytest.raises(RuntimeError):
            run_eval(entry=entry, adapter=CSVAdapter(proj.data_a),
                     block_registry=proj.blocks(), ledger=proj.ledger(),
                     stage=2, score_fn=broken, manifests_dir=proj.manifests,
                     registry=proj.registry())
        # A failed row since December 2026; it is not a measurement.
        assert [r["kind"] for r in proj.rows()] == ["failed"]
        run = proj.eval("H-E")
        assert proj.rows()[-1]["run_id"] == run.run_id

    def test_subperiod_run_of_a_gated_entry(self, proj):
        first = _measured_parent(proj)
        sub = proj.eval("H-P", kind="subperiod", parent_run_id=first.run_id)
        assert sub.run_id != first.run_id

    def test_replay_of_a_recorded_verdict(self, proj):
        _measured_parent(proj)
        result = proj.cli("gate", "H-P", "--replay")
        assert result.exit_code == 0, result.output
        assert proj.rows()[-1]["kind"] == "maintenance"

    def test_replay_of_an_old_blockless_verdict_still_renders(self, proj,
                                                              monkeypatch):
        """A verdict an older tool recorded can still be re-rendered as a
        replay; a replay with no recorded verdict behind it cannot."""
        _measured_parent(proj)
        proj.amend("H-P", "H-P2", [])
        from proofhouse.core import lineage
        monkeypatch.setattr(lineage, "refuse_remeasure",
                            lambda *a, **k: None)
        run = proj.eval("H-P2")
        with pytest.raises(ValueError):
            proj.gate("H-P2", run.run_id, kind="maintenance")
        monkeypatch.setattr(lineage, "refuse_unbound_gate",
                            lambda *a, **k: None)
        proj.gate("H-P2", run.run_id)
        monkeypatch.undo()

        verdict, _ = proj.gate("H-P2", run.run_id, kind="maintenance")
        assert verdict.passed

    def test_stage_one_screening_of_a_blockless_successor(self, proj):
        _measured_parent(proj)
        proj.amend("H-P", "H-P2", [])
        from proofhouse.eval.runner import run_eval as runner
        entry = dict(proj.entry("H-P2"))
        entry["validation_blocks"] = ["S-1"]
        run = runner(entry=entry, adapter=CSVAdapter(proj.data_a),
                     block_registry=proj.blocks(), ledger=proj.ledger(),
                     stage=1, manifests_dir=proj.manifests,
                     registry=proj.registry())
        assert proj.rows()[-1]["run_id"] == run.run_id
        # Blockless at stage 1 too.
        run = proj.eval("H-P2", stage=1)
        assert proj.rows()[-1]["stage"] == 1

    def test_unmeasured_parent_does_not_block_a_blockless_child(self, proj):
        """A parent that only ever ran at stage 1 measured nothing."""
        proj.register("H-P", [])
        proj.eval("H-P", stage=1)
        proj.amend("H-P", "H-P2", [])
        run = proj.eval("H-P2")
        verdict, _ = proj.gate("H-P2", run.run_id)
        assert verdict.passed


# ---------------------------------------------------------------------------
# B. verify warns on records of the old pattern
# ---------------------------------------------------------------------------

def _findings(p):
    from proofhouse.core.verify import verify_all
    return verify_all(registry=p.registry(), ledger=p.ledger(),
                      amendment_log=p.amendments(),
                      block_registry=p.blocks(), manifests_dir=p.manifests)


def _new(findings):
    return [f for f in findings if f.check in ("lineage", "data")]


def _old_pattern(p, monkeypatch, blocks=(), data=None):
    """Record the stranger's pattern as the old tool did, guards off."""
    parent_run = _measured_parent(p)
    p.amend("H-P", "H-P2", list(blocks))
    from proofhouse.core import lineage
    monkeypatch.setattr(lineage, "refuse_remeasure", lambda *a, **k: None)
    monkeypatch.setattr(lineage, "refuse_unbound_gate", lambda *a, **k: None)
    run = p.eval("H-P2", data=data)
    _, gate_id = p.gate("H-P2", run.run_id)
    monkeypatch.undo()
    return parent_run, run, gate_id


class TestVerifyWarnings:

    def test_remeasured_verdict_is_a_warning_naming_the_same_data(
            self, proj, monkeypatch):
        parent_run, run, gate_id = _old_pattern(proj, monkeypatch)
        ok, findings = _findings(proj)
        assert ok, [f for f in findings if f.severity == "error"]
        lineage = [f for f in findings if f.check == "lineage"]
        assert len(lineage) == 1
        f = lineage[0]
        assert f.severity == "warning"
        assert f.where == gate_id
        assert "re-measured data its own line had already measured" in \
            f.message
        assert "not decision-grade" in f.message
        assert "same data hash" in f.message
        assert parent_run.run_id in f.message
        # Not also the no-block warning for the same verdict.
        assert not [x for x in findings if x.check == "data"
                    and x.where == gate_id]

    def test_remeasured_on_different_data_omits_the_same_data_sentence(
            self, proj, monkeypatch):
        _, _, gate_id = _old_pattern(proj, monkeypatch, data=proj.data_b)
        _, findings = _findings(proj)
        lineage = [f for f in findings if f.check == "lineage"]
        assert len(lineage) == 1
        assert "same data hash" not in lineage[0].message

    def test_same_data_under_a_fresh_block_is_warned(self, proj,
                                                     monkeypatch):
        parent_run, _, gate_id = _old_pattern(proj, monkeypatch,
                                              blocks=["V-2"])
        _, findings = _findings(proj)
        lineage = [f for f in findings if f.check == "lineage"]
        assert len(lineage) == 1
        assert lineage[0].where == gate_id
        assert "same data hash" in lineage[0].message

    def test_blockless_verdict_without_a_measured_ancestor(self, proj):
        proj.register("H-SOLO", [])
        run = proj.eval("H-SOLO")
        _, gate_id = proj.gate("H-SOLO", run.run_id)
        ok, findings = _findings(proj)
        assert ok
        data = [f for f in findings if f.check == "data"]
        assert len(data) == 1
        assert data[0].severity == "warning"
        assert data[0].where == gate_id
        assert "spent no validation block" in data[0].message
        assert "cannot tell which data it rests on" in data[0].message
        assert not [f for f in findings if f.check == "lineage"]

    def test_same_data_hash_across_unrelated_entries(self, proj):
        proj.register("H-A", ["V-1"])
        proj.register("H-B", ["V-2"])
        run_a = proj.eval("H-A")
        run_b = proj.eval("H-B")
        ok, findings = _findings(proj)
        assert ok
        data = [f for f in findings if f.check == "data"]
        assert len(data) == 1
        assert data[0].severity == "warning"
        assert run_a.run_id in data[0].message
        assert run_b.run_id in data[0].message

    def test_a_clean_registry_gets_no_new_output(self, proj):
        _measured_parent(proj)
        proj.amend("H-P", "H-P2", ["V-2"])
        run = proj.eval("H-P2", data=proj.data_b)
        proj.gate("H-P2", run.run_id)
        _, findings = _findings(proj)
        assert _new(findings) == []

    def test_a_gate_row_with_no_source_run_is_left_to_the_other_check(
            self, proj):
        """A gate row from before verdicts were bound to an eval run names
        no source. Nothing on record says what it spent, so these checks say
        nothing about it; the manifests check already reports it."""
        proj.ledger().append_row(
            code_hash="c-old", data_hash="d-old", universe="u-old",
            kind="gate", blocks_touched=[], stats_scored=[], outcome="pass")
        _, findings = _findings(proj)
        assert _new(findings) == []

    def test_verify_cli_prints_the_warning(self, proj, monkeypatch):
        _old_pattern(proj, monkeypatch)
        result = proj.cli("verify")
        assert "[lineage]" in result.output
        assert "0 error(s)" in result.output


# ---------------------------------------------------------------------------
# C. report says when no block was spent
# ---------------------------------------------------------------------------

_NONE_SPENT = ("blocks: NONE SPENT. This verdict's evaluation spent no "
               "validation block, so the tool cannot say which data it "
               "rests on.")


class TestReportLine:

    def test_no_block_verdict_with_no_recorded_read(self, proj):
        proj.register("H-SOLO", [])
        run = proj.eval("H-SOLO")
        proj.gate("H-SOLO", run.run_id)
        result = proj.cli("report", "H-SOLO")
        assert result.exit_code == 0, result.output
        assert _NONE_SPENT in result.output
        assert "No block records a read by H-SOLO." in result.output

    def test_no_block_verdict_with_a_recorded_read(self, proj):
        proj.register("H-SOLO", [])
        proj.blocks().consume_block("V-3", "H-SOLO")
        run = proj.eval("H-SOLO")
        proj.gate("H-SOLO", run.run_id)
        result = proj.cli("report", "H-SOLO")
        assert _NONE_SPENT in result.output
        assert "V-3 (segment V)" in result.output
        assert "No block records a read" not in result.output

    def test_absent_when_blocks_were_spent(self, proj):
        _measured_parent(proj)
        result = proj.cli("report", "H-P")
        assert result.exit_code == 0, result.output
        assert "blocks:" not in result.output
        assert "BOUND." in result.output
