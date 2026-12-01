# tests/test_ledger.py — Hand-computed tests for the ledger
"""
Phase 0 Build Plan §6 — Ledger tests.

Tests L-1 through L-9 plus overlap and run_id uniqueness.
Spec from §4.3 and governance sub-rules 7a–7h:
    "kind: explore | eval | gate | maintenance"
    "7b: Per-universe counters, with declared overlap policy."
    "7e: Dedup by code hash + data hash + universe."
    "7f: Row written at scoring time, not completion."
    "7g: kind: maintenance rows: logged, excluded from multiplicity."
"""

import os
import tempfile

import pytest

from proofhouse.core.ledger import Ledger


class TestLedger:
    """L-1 through L-9: ledger counting, chaining, and persistence."""

    def _make_ledger(self, tmpdir=None):
        """Create a ledger in a temp directory."""
        if tmpdir is None:
            tmpdir = tempfile.mkdtemp()
        path = os.path.join(tmpdir, "ledger.jsonl")
        return Ledger(path)

    def test_l1_dedup(self):
        """L-1 (dedup, rule 7e): identical code_hash + data_hash + universe → counted once.

        Rows: (cA, dA, uX), (cB, dB, uX), (cA, dA, uX).
        count_trials("uX") == 2, not 3.
        """
        ledger = self._make_ledger()

        # Eval rows, which carry real hashes. Explore rows are never
        # de-duplicated (D-16); see TestExploreRowsAlwaysCount.
        ledger.append_row(code_hash="cA", data_hash="dA", universe="uX",
                          kind="eval", blocks_touched=[], stats_scored=[])
        ledger.append_row(code_hash="cB", data_hash="dB", universe="uX",
                          kind="eval", blocks_touched=[], stats_scored=[])
        ledger.append_row(code_hash="cA", data_hash="dA", universe="uX",
                          kind="eval", blocks_touched=[], stats_scored=[])

        assert ledger.count_trials("uX") == 2

    def test_l2_maintenance_excluded(self):
        """L-2 (maintenance, 7g): maintenance rows excluded from count.

        Four rows, one kind: maintenance → count_trials == 3.
        """
        ledger = self._make_ledger()

        ledger.append_row(code_hash="c1", data_hash="d1", universe="u1",
                          kind="explore", blocks_touched=[], stats_scored=[])
        ledger.append_row(code_hash="c2", data_hash="d2", universe="u1",
                          kind="eval", blocks_touched=[], stats_scored=[])
        ledger.append_row(code_hash="c3", data_hash="d3", universe="u1",
                          kind="maintenance", blocks_touched=[], stats_scored=[])
        ledger.append_row(code_hash="c4", data_hash="d4", universe="u1",
                          kind="gate", blocks_touched=[], stats_scored=[])

        assert ledger.count_trials("u1") == 3

    def test_l3_per_universe(self):
        """L-3 (per-universe, 7b): independent counts per universe.

        2 rows on uA, 3 on uB → count("uA") == 2, count("uB") == 3.
        """
        ledger = self._make_ledger()

        # 2 on uA
        ledger.append_row(code_hash="c1", data_hash="d1", universe="uA",
                          kind="explore", blocks_touched=[], stats_scored=[])
        ledger.append_row(code_hash="c2", data_hash="d2", universe="uA",
                          kind="explore", blocks_touched=[], stats_scored=[])

        # 3 on uB
        ledger.append_row(code_hash="c3", data_hash="d3", universe="uB",
                          kind="explore", blocks_touched=[], stats_scored=[])
        ledger.append_row(code_hash="c4", data_hash="d4", universe="uB",
                          kind="explore", blocks_touched=[], stats_scored=[])
        ledger.append_row(code_hash="c5", data_hash="d5", universe="uB",
                          kind="explore", blocks_touched=[], stats_scored=[])

        assert ledger.count_trials("uA") == 2
        assert ledger.count_trials("uB") == 3

    def test_l4_overlap_policy(self):
        """L-4 (overlap policy, 7b): overlapping universes share count.

        uA and uB share an instrument. Rows on either universe should
        be counted when querying the shared universe.

        Implementation: declare_overlap("uA", "uB") → they share a count.
        """
        ledger = self._make_ledger()
        ledger.declare_overlap("uA", "uB")

        # 3 on uA
        ledger.append_row(code_hash="c1", data_hash="d1", universe="uA",
                          kind="explore", blocks_touched=[], stats_scored=[])
        ledger.append_row(code_hash="c2", data_hash="d2", universe="uA",
                          kind="explore", blocks_touched=[], stats_scored=[])
        ledger.append_row(code_hash="c3", data_hash="d3", universe="uA",
                          kind="explore", blocks_touched=[], stats_scored=[])

        # 2 on uB
        ledger.append_row(code_hash="c4", data_hash="d4", universe="uB",
                          kind="explore", blocks_touched=[], stats_scored=[])
        ledger.append_row(code_hash="c5", data_hash="d5", universe="uB",
                          kind="explore", blocks_touched=[], stats_scored=[])

        # Both should report 5 total (shared count)
        assert ledger.count_trials("uA") == 5
        assert ledger.count_trials("uB") == 5

    def test_l5_write_timing(self):
        """L-5 (write timing, 7f): a run that raises after scoring still
        leaves its ledger row.

        The ledger row is written at scoring time (append_row), not at
        run completion. If subsequent processing raises, the row persists.
        """
        tmpdir = tempfile.mkdtemp()
        ledger = self._make_ledger(tmpdir)

        # Write a row
        ledger.append_row(code_hash="c1", data_hash="d1", universe="u1",
                          kind="explore", blocks_touched=[], stats_scored=["alpha"])

        # Simulate: subsequent processing raises
        # (The ledger row should already be persisted to disk)

        # Reload from disk — the row must survive
        ledger2 = Ledger(os.path.join(tmpdir, "ledger.jsonl"))
        assert ledger2.count_trials("u1") == 1

    def test_dedup_different_universe_not_deduped(self):
        """Same code+data on different universes → counted independently."""
        ledger = self._make_ledger()

        ledger.append_row(code_hash="c1", data_hash="d1", universe="uA",
                          kind="explore", blocks_touched=[], stats_scored=[])
        ledger.append_row(code_hash="c1", data_hash="d1", universe="uB",
                          kind="explore", blocks_touched=[], stats_scored=[])

        assert ledger.count_trials("uA") == 1
        assert ledger.count_trials("uB") == 1

    def test_dedup_row_still_logged(self):
        """Dedup prevents counting but the row is still written to the file."""
        tmpdir = tempfile.mkdtemp()
        ledger = self._make_ledger(tmpdir)

        ledger.append_row(code_hash="c1", data_hash="d1", universe="uX",
                          kind="eval", blocks_touched=[], stats_scored=[])
        ledger.append_row(code_hash="c1", data_hash="d1", universe="uX",
                          kind="eval", blocks_touched=[], stats_scored=[])

        # Count excludes duplicates
        assert ledger.count_trials("uX") == 1

        # But both rows exist in the file
        with open(os.path.join(tmpdir, "ledger.jsonl")) as f:
            lines = [l.strip() for l in f if l.strip()]
        assert len(lines) == 2

    def test_empty_universe_count(self):
        """Counting trials for an unseen universe returns 0."""
        ledger = self._make_ledger()
        assert ledger.count_trials("never-seen") == 0

    def test_l6_rows_carry_hash_and_prev(self):
        """L-6: Ledger rows carry hash and prev fields forming a chain.

        The ledger is the multiple-testing counter — the highest-value
        tampering target. Every row must be chained.
        """
        ledger = self._make_ledger()

        ledger.append_row(code_hash="c1", data_hash="d1", universe="u1",
                          kind="explore", blocks_touched=[], stats_scored=[])
        ledger.append_row(code_hash="c2", data_hash="d2", universe="u1",
                          kind="explore", blocks_touched=[], stats_scored=[])

        rows = ledger.all_rows()
        assert "hash" in rows[0], "row 0 must have hash"
        assert "prev" not in rows[0], "row 0 is genesis — no prev"
        assert "hash" in rows[1], "row 1 must have hash"
        assert "prev" in rows[1], "row 1 must have prev"
        assert rows[1]["prev"] == rows[0]["hash"], "prev must point to preceding hash"

    def test_l7_deletion_detected(self):
        """L-7: Deleting a ledger row → chain verification fails.

        Even if prev pointers are rewritten, the hash changes because
        prev is included in the hashed payload.
        """
        tmpdir = tempfile.mkdtemp()
        ledger = self._make_ledger(tmpdir)

        ledger.append_row(code_hash="c1", data_hash="d1", universe="u1",
                          kind="explore", blocks_touched=[], stats_scored=[])
        ledger.append_row(code_hash="c2", data_hash="d2", universe="u1",
                          kind="explore", blocks_touched=[], stats_scored=[])
        ledger.append_row(code_hash="c3", data_hash="d3", universe="u1",
                          kind="explore", blocks_touched=[], stats_scored=[])

        # Verify the intact chain
        ok, errors = ledger.verify()
        assert ok, "Intact chain should verify"

        # Tamper: delete the middle row from disk and memory
        import json
        path = os.path.join(tmpdir, "ledger.jsonl")
        with open(path) as f:
            lines = [l.strip() for l in f if l.strip()]
        assert len(lines) == 3

        # Delete middle line and rewrite file
        tampered_lines = [lines[0], lines[2]]
        with open(path, "w") as f:
            for line in tampered_lines:
                f.write(line + "\n")

        # Reload — should detect the break
        ledger2 = Ledger(path)
        ok2, errors2 = ledger2.verify()
        assert not ok2, "Deletion should be detected"
        assert len(errors2) > 0

    def test_l8_canonical_json_on_disk(self):
        """L-8: Ledger writes canonical JSON (sorted keys, compact separators)."""
        tmpdir = tempfile.mkdtemp()
        ledger = self._make_ledger(tmpdir)

        ledger.append_row(code_hash="c1", data_hash="d1", universe="u1",
                          kind="explore", blocks_touched=["B-1"],
                          stats_scored=["alpha"])

        import json
        path = os.path.join(tmpdir, "ledger.jsonl")
        with open(path) as f:
            line = f.readline().strip()

        # Canonical JSON has sorted keys and compact separators
        parsed = json.loads(line)
        # Re-serialize with canonical rules and verify it matches
        reserialized = json.dumps(parsed, sort_keys=True, separators=(",", ":"))
        assert line == reserialized, (
            "Ledger should write canonical JSON. Got:\n{}\nExpected:\n{}".format(
                line, reserialized
            )
        )

    def test_overlap_persisted_across_sessions(self):
        """Overlap declarations survive reload.

        Declarations are stored as special rows in the JSONL,
        so they are replayed on init.
        """
        tmpdir = tempfile.mkdtemp()
        path = os.path.join(tmpdir, "ledger.jsonl")

        # Session 1: declare overlap and add rows
        ledger1 = Ledger(path)
        ledger1.declare_overlap("uA", "uB")
        ledger1.append_row(code_hash="c1", data_hash="d1", universe="uA",
                           kind="explore", blocks_touched=[], stats_scored=[])
        ledger1.append_row(code_hash="c2", data_hash="d2", universe="uB",
                           kind="explore", blocks_touched=[], stats_scored=[])
        assert ledger1.count_trials("uA") == 2

        # Session 2: reload — overlap should be replayed
        ledger2 = Ledger(path)
        assert ledger2.count_trials("uA") == 2, "Overlap must survive reload"
        assert ledger2.count_trials("uB") == 2

    def test_l9_verify_survives_reload(self):
        """L-9: verify() passes after reload from disk.

        This is the round-trip integrity test. Write rows, reload from
        the JSONL file, and verify the chain. If hash were missing from
        the on-disk format, this test would fail.
        """
        tmpdir = tempfile.mkdtemp()
        path = os.path.join(tmpdir, "ledger.jsonl")

        # Session 1: write rows
        ledger1 = Ledger(path)
        ledger1.append_row(code_hash="c1", data_hash="d1", universe="u1",
                           kind="explore", blocks_touched=[], stats_scored=[])
        ledger1.append_row(code_hash="c2", data_hash="d2", universe="u1",
                           kind="eval", blocks_touched=[], stats_scored=[])
        ledger1.append_row(code_hash="c3", data_hash="d3", universe="u1",
                           kind="gate", blocks_touched=[], stats_scored=[])

        # In-memory verify
        ok1, errors1 = ledger1.verify()
        assert ok1, "In-memory chain must verify"

        # Session 2: reload and verify
        ledger2 = Ledger(path)
        ok2, errors2 = ledger2.verify()
        assert ok2, (
            "Reloaded chain must verify. Errors: {}".format(errors2)
        )

        # Also verify hash and prev are present
        rows = ledger2.all_rows()
        assert rows[0].get("hash") is not None, "hash must survive reload"
        assert "prev" not in rows[0], "genesis has no prev"
        assert rows[1].get("prev") == rows[0].get("hash")

    def test_overlap_and_append_run_ids_unique(self):
        """OVL and R run_ids must not collide.

        declare_overlap must increment _next_run so that a subsequent
        append_row doesn't reuse the same number.
        """
        ledger = self._make_ledger()

        ledger.declare_overlap("uA", "uB")
        ledger.append_row(code_hash="c1", data_hash="d1", universe="uA",
                          kind="explore", blocks_touched=[], stats_scored=[])

        rows = ledger.all_rows()
        run_ids = [r["run_id"] for r in rows]
        assert len(run_ids) == len(set(run_ids)), (
            "run_ids must be unique, got: {}".format(run_ids)
        )


class TestTheResultBindingFields:
    """Phase 2d. The row is where "which numbers" stops being prose.

    Every field is omitted when None so that every pre-existing row keeps
    its hash — the same rule stage, segment, p_value and entry_hash were
    added under. A field added to a row after hashing would leave the stored
    hash disagreeing with the row's contents and break the chain.
    """

    def _ledger(self):
        return Ledger(os.path.join(tempfile.mkdtemp(), "ledger.jsonl"))

    def test_a_row_that_does_not_use_them_carries_no_new_field(self):
        """The regression that matters. Canonical rule 5 makes absent and
        null the same thing, so a field written as None would change nothing
        — but a field written as a default (0, "", {}) would silently rewrite
        the hash of every row that does not use it, and the live ledger's
        eleven rows predate all four of these.

        Asserted as an exact key set rather than as a pinned hash: the row
        carries a wall-clock ts_utc, so its hash is not reproducible across
        runs. The key set is the property that actually matters."""
        ledger = self._ledger()
        ledger.append_row(code_hash="c1", data_hash="d1", universe="u1",
                          kind="eval", blocks_touched=[], stats_scored=["ic"])
        row = ledger.all_rows()[0]

        assert set(row) == {
            "run_id", "ts_utc", "kind", "registry_ref", "universe",
            "blocks_touched", "code_hash", "data_hash", "stats_scored",
            "outcome", "hash",
        }

    def test_the_digests_are_inside_the_hashed_payload(self):
        ledger = self._ledger()
        ledger.append_row(code_hash="c1", data_hash="d1", universe="u1",
                          kind="eval", blocks_touched=[], stats_scored=["ic"],
                          result_hash="sha256:aaa", manifest_hash="sha256:bbb")
        row = ledger.all_rows()[0]
        assert row["result_hash"] == "sha256:aaa"
        assert row["manifest_hash"] == "sha256:bbb"

        from proofhouse.chain.hashing import content_hash
        assert content_hash(row) == row["hash"]

    def test_a_gate_row_carries_its_criterion_outcomes(self):
        ledger = self._ledger()
        criteria = [{"name": "g1", "statistic": "ic", "comparator": ">=",
                     "threshold": "0.05", "threshold_source": "literal",
                     "actual": "0.038898000000000002", "passed": False}]
        ledger.append_row(code_hash="c1", data_hash="d1", universe="u1",
                          kind="gate", blocks_touched=[], stats_scored=["ic"],
                          registry_ref="H-1", outcome="fail",
                          source_eval_run_id="R-000001",
                          result_hash="sha256:aaa", criteria=criteria)
        row = ledger.all_rows()[0]

        assert row["source_eval_run_id"] == "R-000001"
        assert row["criteria"] == criteria
        ok, errors = ledger.verify()
        assert ok, errors

    def test_a_replay_may_carry_them_too(self):
        """kind='maintenance' is an explicit re-render of a recorded verdict.
        It is the same claim about the same numbers, so it carries the same
        fields — and _EXCLUDED_KINDS keeps it out of the trial count."""
        ledger = self._ledger()
        ledger.append_row(code_hash="c1", data_hash="d1", universe="u1",
                          kind="maintenance", blocks_touched=[],
                          stats_scored=["ic"], registry_ref="H-1",
                          outcome="fail", source_eval_run_id="R-000001",
                          criteria=[{"name": "g1"}])
        assert ledger.count_trials("u1") == 0

    def test_another_kind_may_not_claim_a_verdict(self):
        """A row claiming criterion outcomes is claiming a verdict was
        rendered, and only the gate path renders one. An explore row
        asserting them would be a verdict recorded outside the gate path,
        which is what the binding exists to make impossible."""
        ledger = self._ledger()
        with pytest.raises(ValueError) as exc:
            ledger.append_row(code_hash="c1", data_hash="d1", universe="u1",
                              kind="explore", blocks_touched=[],
                              stats_scored=[], criteria=[{"name": "g1"}])
        assert "kind='gate'" in str(exc.value)

        with pytest.raises(ValueError):
            ledger.append_row(code_hash="c1", data_hash="d1", universe="u1",
                              kind="eval", blocks_touched=[], stats_scored=[],
                              source_eval_run_id="R-000001")


class TestExploreRowsAlwaysCount:
    """D-16: every logged exploration run is one trial.

    `proofhouse explore` stamps a row with the git HEAD as its code hash and
    the literal word 'manual' as its data hash. Neither identifies what was
    run, so two exploration runs logged at one commit used to collapse into
    one trial. The (code_hash, data_hash, universe) de-duplication stays for
    every other kind, where it does real work: it is what stops a gate row
    being counted on top of the eval it gated.
    """

    def _ledger(self):
        return Ledger(os.path.join(tempfile.mkdtemp(), "ledger.jsonl"))

    def _explore(self, ledger, universe="u", code="git:abc123"):
        ledger.append_row(code_hash=code, data_hash="manual",
                          universe=universe, kind="explore",
                          blocks_touched=[], stats_scored=[])

    def test_three_explore_runs_at_one_commit_are_three_trials(self):
        ledger = self._ledger()
        for _ in range(3):
            self._explore(ledger)
        assert ledger.count_trials("u") == 3
        assert ledger.count_trials_stage2("u") == 3

    def test_explore_runs_outside_a_git_repository_all_count(self):
        """No repository means code_hash 'unknown' on every row."""
        ledger = self._ledger()
        for _ in range(4):
            self._explore(ledger, code="unknown")
        assert ledger.count_trials("u") == 4

    def test_a_gate_row_still_shares_its_evals_trial(self):
        """The de-duplication that matters is untouched."""
        ledger = self._ledger()
        ledger.append_row(code_hash="c1", data_hash="d1", universe="u",
                          kind="eval", blocks_touched=[], stats_scored=[],
                          stage=2)
        ledger.append_row(code_hash="c1", data_hash="d1", universe="u",
                          kind="gate", blocks_touched=[], stats_scored=[])
        assert ledger.count_trials("u") == 1
        assert ledger.count_trials_stage2("u") == 1

    def test_an_explore_row_does_not_hide_a_later_row(self):
        """An explore row and an eval row that happen to share both hashes
        are two runs. The explore row must not enter the duplicate set."""
        ledger = self._ledger()
        self._explore(ledger, code="git:abc123")
        ledger.append_row(code_hash="git:abc123", data_hash="manual",
                          universe="u", kind="eval", blocks_touched=[],
                          stats_scored=[])
        assert ledger.count_trials("u") == 2

    def test_explore_rows_count_across_declared_overlap(self):
        ledger = self._ledger()
        ledger.declare_overlap("uA", "uB")
        self._explore(ledger, universe="uA")
        self._explore(ledger, universe="uA")
        self._explore(ledger, universe="uB")
        assert ledger.count_trials("uA") == 3
        assert ledger.count_trials("uB") == 3

    def test_maintenance_rows_stay_out(self):
        ledger = self._ledger()
        self._explore(ledger)
        ledger.append_row(code_hash="git:abc123", data_hash="manual",
                          universe="u", kind="maintenance",
                          blocks_touched=[], stats_scored=[])
        assert ledger.count_trials("u") == 1


class TestStage1RowDoesNotHideStage2Row:
    """In the stage-2 count, a stage-1 row is left out. It used to be left
    out only after its hashes had been noted as seen, so a later stage-2 row
    with the same code and data was dropped as a duplicate of a row that
    was itself not counted. The stage-2 count then read one too few."""

    def _ledger(self):
        return Ledger(os.path.join(tempfile.mkdtemp(), "ledger.jsonl"))

    def test_stage2_row_after_a_stage1_row_with_the_same_hashes(self):
        ledger = self._ledger()
        ledger.append_row(code_hash="c1", data_hash="d1", universe="u",
                          kind="eval", blocks_touched=[], stats_scored=[],
                          stage=1)
        ledger.append_row(code_hash="c1", data_hash="d1", universe="u",
                          kind="eval", blocks_touched=[], stats_scored=[],
                          stage=2)
        assert ledger.count_trials_stage2("u") == 1
        # The full count is unchanged: one (code, data, universe) triple.
        assert ledger.count_trials("u") == 1

    def test_two_stage2_rows_with_the_same_hashes_are_still_one(self):
        ledger = self._ledger()
        for _ in range(2):
            ledger.append_row(code_hash="c1", data_hash="d1", universe="u",
                              kind="eval", blocks_touched=[],
                              stats_scored=[], stage=2)
        assert ledger.count_trials_stage2("u") == 1


class TestExploreCommandCountsEachCall:
    """The command itself, as a user runs it: three calls, three trials."""

    def test_three_calls_in_one_directory(self):
        from click.testing import CliRunner

        from proofhouse.cli.main import cli

        runner = CliRunner()
        with runner.isolated_filesystem():
            counts = []
            for _ in range(3):
                result = runner.invoke(cli, ["explore", "-u", "demo"])
                assert result.exit_code == 0, result.output
                counts.append(result.output.strip().rsplit(" ", 1)[-1])
            assert counts == ["1", "2", "3"]
