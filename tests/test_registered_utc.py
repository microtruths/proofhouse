# tests/test_registered_utc.py — the tool stamps the registration date
"""
BACKLOG D-15. `register` stamped `created_utc` only when the entry file left
it empty, so an entry registered today with an earlier `created_utc` in its
file was accepted as written. `verify` decides holdout versus embargo by
comparing a block's end date with that date, so a backdated entry made a
block that existed at registration look as if it postdated it, and the
HOLDOUT warning did not appear. A successor copied from its parent's stored
file did the same by accident: it carried the parent's date.

Retro-filing is allowed, so the claimed date stays. Version 3 adds
`registered_utc`, stamped by the tool inside the hashed record, and every
time check reads it. These tests pin:

  - a backdated entry gets today's registered_utc, draws the HOLDOUT warning
    for a block that existed at registration, and draws a retro-filed warning
  - a supplied registered_utc is refused, with nothing written
  - an entry with no date gets both dates equal and no retro-filed warning
  - registered_utc is inside the hash
  - amend: a successor copied from the parent's stored file does not carry
    the parent's dates, and the diff lists no stamped date; a different
    created_utc is kept as a claim; a foreign registered_utc is refused
  - an entry stamped earlier than the one before it in the chain is warned
  - v1 and v2 records keep their own rules, are not asked for the field, and
    time checks fall back to created_utc for them
  - the report's `registered :` line
"""

import copy
import os
import tempfile

import pytest
import yaml
from click.testing import CliRunner

import proofhouse.core.registry as registry_module
from proofhouse.chain.chain import build_chain
from proofhouse.core.amend import AmendmentLog, file_amendment
from proofhouse.core.blocks import BlockRegistry
from proofhouse.core.gate import evaluate_gate
from proofhouse.core.registry import Registry
from proofhouse.core.report import build_report, render_text
from proofhouse.core.verify import verify_all
from proofhouse.eval.types import ScoredResult
from proofhouse.schema.validate import ValidationError, validate_entry
from proofhouse.schema.versions import SCHEMA_VERSION

TODAY = "2026-12-01T09:00:00Z"
LATER = "2026-12-03T10:30:00Z"
OLD_CLAIM = "2026-07-22T00:00:00Z"


def _entry(entry_id="H-2026-001", validation_blocks=None):
    """A minimally valid entry as an author writes it: no registered_utc.
    Inlined rather than imported; pytest does not put sibling test files on
    sys.path."""
    return {
        "schema_version": SCHEMA_VERSION,
        "id": entry_id,
        "status": "registered",
        "depends_on": [],
        "mechanism": {
            "class": "funding-basis",
            "counterparty": "Leveraged longs paying funding on perpetuals",
            "claim": "Funding rate predicts subsequent returns",
            "expected_effect_size": "1.2",
            "expected_decay": "6 months",
        },
        "signal": {
            "inputs": ["funding_rate"],
            "transform": "z-score over trailing 12 periods",
            "frequency": "8h",
            "parameters": {"k": 12, "threshold": "0.8"},
        },
        "universe": {"id": "perps", "venues": ["venue"],
                     "instruments": "top 20"},
        "feasibility": {
            "min_order_notional_usd": "10",
            "sleeve_range": ["100", "20000"],
            "instruments_held": 8,
            "rebalance_band": "0.15",
        },
        "costs": {"model_ref": "costs/taker-v1"},
        "gate": {
            "statistic": "ic",
            "combination": "g1",
            "criteria": {
                "g1": {"comparator": ">", "threshold": {"literal": "0.05"}},
            },
            "benchmark": "zero",
            "benchmark_justification": "No market factor to subtract.",
            "benchmark_sensitivity": ["zero", "mean-subtraction"],
            "on_pass": "promote",
            "on_fail": "retire",
        },
        "p_value_sidedness": "one-sided",
        "fdr_method": "by",
        "fdr_method_justification": "Hypotheses share one universe.",
        "pass_licenses": "A shadow trial.",
        "pass_does_not_establish": "Deployable alpha.",
        "live_gate": {"min_duration_weeks": 6},
        "validation_blocks": list(validation_blocks or []),
        "seam_acknowledged": False,
        "diagnostics": [],
        "power_check": {
            "inputs": {"effect_size": "1.2"},
            "value": {"pending": True,
                      "fill_rule": "power(effect_size, blocks)"},
        },
        "prior_art": [],
    }


def _legacy(entry_id, version, created=OLD_CLAIM, blocks=None):
    """An entry as an older tool wrote it: its own version, a created_utc,
    no registered_utc. A v1 record also lacks the v2 fields."""
    entry = _entry(entry_id, validation_blocks=blocks)
    entry["schema_version"] = version
    entry["created_utc"] = created
    if version < 2:
        for key in ("p_value_sidedness", "fdr_method",
                    "fdr_method_justification"):
            del entry[key]
    return entry


def _write_chained(entries):
    """Write records to disk as a hash chain, bypassing the registry, the way
    older records exist on disk. Returns the registry directory."""
    registry_dir = os.path.join(tempfile.mkdtemp(), "registry")
    os.makedirs(registry_dir)
    for record in build_chain(entries):
        path = os.path.join(registry_dir, "{}.yaml".format(record["id"]))
        with open(path, "w") as fh:
            yaml.dump(record, fh, default_flow_style=False, sort_keys=True,
                      allow_unicode=True)
    return registry_dir


def _blocks(*specs):
    """specs: (id, end) pairs, each a complete V block."""
    registry = BlockRegistry()
    for block_id, end in specs:
        registry.add_block({
            "id": block_id, "start": "2026-01-01", "end": end,
            "segment": "V", "data_complete": True, "completed_at": end,
            "sources": ["source"], "seams": [],
        })
    return registry


@pytest.fixture
def clock(monkeypatch):
    """Pin the registration clock. Returns a setter for later instants.
    raising=False so the tests fail on their assertions, not on a missing
    attribute, when run against a build without the clock."""
    state = {"now": TODAY}
    monkeypatch.setattr(registry_module, "utc_now", lambda: state["now"],
                        raising=False)

    def set_now(value):
        state["now"] = value
    return set_now


def _temporal(findings, word):
    return [f for f in findings
            if f.check == "temporal" and word in f.message]


# ---------------------------------------------------------------------------
# A backdated entry
# ---------------------------------------------------------------------------

class TestABackdatedEntry:

    def _register(self):
        blocks = _blocks(("V-OLD", "2026-11-01"))
        registry = Registry(os.path.join(tempfile.mkdtemp(), "registry"),
                            block_registry=blocks)
        entry = _entry(validation_blocks=["V-OLD"])
        entry["created_utc"] = OLD_CLAIM
        stored = registry.register(entry)
        return registry, blocks, stored

    def test_it_gets_todays_registered_utc_and_keeps_its_claim(self, clock):
        _, _, stored = self._register()
        assert stored["registered_utc"] == TODAY
        assert stored["created_utc"] == OLD_CLAIM

    def test_verify_prints_the_holdout_warning(self, clock):
        """The block ended 2026-11-01, after the claimed date and before the
        day the entry entered the registry. It existed at registration."""
        registry, blocks, _ = self._register()
        ok, findings = verify_all(registry=registry, block_registry=blocks)

        assert ok, [str(f) for f in findings]
        holdout = _temporal(findings, "HOLDOUT")
        assert len(holdout) == 1
        assert "V-OLD" in holdout[0].message
        assert "2026-12-01" in holdout[0].message

    def test_verify_prints_the_retro_filed_warning(self, clock):
        registry, blocks, _ = self._register()
        _, findings = verify_all(registry=registry, block_registry=blocks)

        retro = _temporal(findings, "retro-filed")
        assert len(retro) == 1
        assert retro[0].severity == "warning"
        assert OLD_CLAIM in retro[0].message
        assert TODAY in retro[0].message

    def test_a_claim_later_than_registration_is_also_retro_filed(self, clock):
        registry = Registry(os.path.join(tempfile.mkdtemp(), "registry"))
        entry = _entry()
        entry["created_utc"] = "2026-12-20T00:00:00Z"
        registry.register(entry)

        _, findings = verify_all(registry=registry)
        retro = _temporal(findings, "retro-filed")
        assert len(retro) == 1
        assert "after" in retro[0].message

    def test_a_claim_within_a_day_is_not_retro_filed(self, clock):
        registry = Registry(os.path.join(tempfile.mkdtemp(), "registry"))
        entry = _entry()
        entry["created_utc"] = "2026-11-30T12:00:00Z"
        registry.register(entry)

        _, findings = verify_all(registry=registry)
        assert _temporal(findings, "retro-filed") == []


# ---------------------------------------------------------------------------
# A supplied registered_utc
# ---------------------------------------------------------------------------

class TestASuppliedRegisteredUtc:

    def test_it_is_refused_and_nothing_is_written(self, clock):
        registry_dir = os.path.join(tempfile.mkdtemp(), "registry")
        registry = Registry(registry_dir)
        entry = _entry()
        entry["registered_utc"] = OLD_CLAIM

        with pytest.raises(ValidationError) as exc_info:
            registry.register(entry)

        message = str(exc_info.value)
        assert "registered_utc" in message
        assert "stamps" in message
        assert "Remove registered_utc" in message
        assert not os.path.exists(registry_dir) or os.listdir(registry_dir) == []
        assert Registry(registry_dir).list_entries() == []

    def test_the_cli_refuses_it_too(self, clock):
        runner = CliRunner()
        from proofhouse.cli.main import cli
        with runner.isolated_filesystem():
            entry = _entry()
            entry["registered_utc"] = TODAY
            with open("entry.yaml", "w") as fh:
                yaml.dump(entry, fh)
            result = runner.invoke(cli, ["register", "entry.yaml"])
            assert result.exit_code == 1
            assert "Remove registered_utc" in result.output
            assert os.listdir(os.path.join(".proofhouse", "registry")) == []


# ---------------------------------------------------------------------------
# An entry with no date
# ---------------------------------------------------------------------------

class TestAnEntryWithNoDate:

    def test_both_dates_are_the_same_instant(self, clock):
        registry = Registry(os.path.join(tempfile.mkdtemp(), "registry"))
        stored = registry.register(_entry())
        assert stored["registered_utc"] == TODAY
        assert stored["created_utc"] == TODAY

    def test_no_retro_filed_warning(self, clock):
        registry = Registry(os.path.join(tempfile.mkdtemp(), "registry"))
        registry.register(_entry())
        ok, findings = verify_all(registry=registry)
        assert ok, [str(f) for f in findings]
        assert _temporal(findings, "retro-filed") == []
        assert [f for f in findings if f.check == "schema"] == []


# ---------------------------------------------------------------------------
# The stamp is inside the hash
# ---------------------------------------------------------------------------

class TestTheStampIsHashed:

    def test_editing_it_in_the_stored_file_breaks_the_chain(self, clock):
        registry_dir = os.path.join(tempfile.mkdtemp(), "registry")
        Registry(registry_dir).register(_entry())

        path = os.path.join(registry_dir, "H-2026-001.yaml")
        with open(path) as fh:
            record = yaml.safe_load(fh)
        assert record["registered_utc"] == TODAY
        record["registered_utc"] = "2026-06-01T00:00:00Z"
        with open(path, "w") as fh:
            yaml.dump(record, fh, default_flow_style=False, sort_keys=True)

        ok, errors = Registry(registry_dir).verify()
        assert ok is False
        assert errors[0]["kind"] == "hash_mismatch"


# ---------------------------------------------------------------------------
# amend with a successor copied from the parent's stored file
# ---------------------------------------------------------------------------

class TestAmendWithACopiedSuccessor:

    def _setup(self, clock, parent_claim=None):
        root = tempfile.mkdtemp()
        registry_dir = os.path.join(root, "registry")
        registry = Registry(registry_dir)
        parent = _entry("H-2026-001")
        if parent_claim:
            parent["created_utc"] = parent_claim
        registry.register(parent)
        log = AmendmentLog(os.path.join(root, "amendments.jsonl"))

        with open(os.path.join(registry_dir, "H-2026-001.yaml")) as fh:
            successor = yaml.safe_load(fh)
        successor["id"] = "H-2026-002"
        successor["depends_on"] = ["H-2026-001"]
        successor["gate"]["criteria"]["g1"]["threshold"]["literal"] = "0.00"

        clock(LATER)
        return registry, log, successor

    def _amend(self, registry, log, successor):
        return file_amendment(
            registry=registry, amendment_log=log, entry_id="H-2026-001",
            amended_entry=successor, rationale="lower the bar",
            impact="none: no new verdict on spent data")

    def test_the_parents_dates_are_not_carried(self, clock):
        registry, log, successor = self._setup(clock)
        assert successor["registered_utc"] == TODAY      # the copy carries it

        registered, record = self._amend(registry, log, successor)

        assert registered["registered_utc"] == LATER
        assert registered["created_utc"] == LATER
        fields = [c["field"] for c in record["diff"]]
        assert fields == ["gate.criteria.g1.threshold.literal"]

    def test_a_retro_filed_parents_claim_is_not_carried(self, clock):
        registry, log, successor = self._setup(clock, parent_claim=OLD_CLAIM)
        assert successor["created_utc"] == OLD_CLAIM

        registered, record = self._amend(registry, log, successor)

        assert registered["created_utc"] == LATER
        assert "created_utc" not in [c["field"] for c in record["diff"]]

    def test_a_deliberately_different_created_utc_is_kept(self, clock):
        registry, log, successor = self._setup(clock)
        successor["created_utc"] = "2026-11-15T00:00:00Z"

        registered, record = self._amend(registry, log, successor)

        assert registered["created_utc"] == "2026-11-15T00:00:00Z"
        assert registered["registered_utc"] == LATER
        assert "registered_utc" not in [c["field"] for c in record["diff"]]

    def test_a_foreign_registered_utc_is_refused(self, clock):
        registry, log, successor = self._setup(clock)
        successor["registered_utc"] = "2026-11-15T00:00:00Z"

        with pytest.raises(ValidationError) as exc_info:
            self._amend(registry, log, successor)

        assert "Remove registered_utc" in str(exc_info.value)
        assert [e["id"] for e in registry.list_entries()] == ["H-2026-001"]
        assert log.all_rows() == []

    def test_a_copy_that_changes_nothing_else_is_still_an_empty_diff(
            self, clock):
        """The stamped dates must not be what makes a diff non-empty."""
        registry, log, successor = self._setup(clock)
        successor["gate"]["criteria"]["g1"]["threshold"]["literal"] = "0.05"

        with pytest.raises(ValueError, match="empty diff"):
            self._amend(registry, log, successor)


# ---------------------------------------------------------------------------
# Out of order
# ---------------------------------------------------------------------------

class TestOutOfOrder:

    def test_a_stamp_earlier_than_the_entry_before_it_is_warned(self, clock):
        registry = Registry(os.path.join(tempfile.mkdtemp(), "registry"))
        clock(LATER)
        registry.register(_entry("H-2026-001"))
        clock(TODAY)
        registry.register(_entry("H-2026-002"))

        ok, findings = verify_all(registry=registry)

        assert ok, [str(f) for f in findings]
        out_of_order = _temporal(findings, "out of order")
        assert len(out_of_order) == 1
        assert out_of_order[0].severity == "warning"
        assert out_of_order[0].where == "H-2026-002"
        assert "H-2026-001" in out_of_order[0].message
        assert TODAY in out_of_order[0].message
        assert LATER in out_of_order[0].message

    def test_stamps_in_order_are_not_warned(self, clock):
        registry = Registry(os.path.join(tempfile.mkdtemp(), "registry"))
        registry.register(_entry("H-2026-001"))
        clock(LATER)
        registry.register(_entry("H-2026-002"))

        _, findings = verify_all(registry=registry)
        assert _temporal(findings, "out of order") == []


# ---------------------------------------------------------------------------
# Version 3, and the records before it
# ---------------------------------------------------------------------------

class TestVersionThree:

    def test_the_tool_writes_version_3(self):
        assert SCHEMA_VERSION == 3

    def test_a_v3_record_without_the_stamp_is_refused(self):
        """A version 3 record not written by `register` (built by hand)."""
        entry = _entry()
        entry["created_utc"] = TODAY
        with pytest.raises(ValidationError, match="V-18"):
            validate_entry(entry)

    def test_a_malformed_stamp_is_refused(self):
        entry = _entry()
        entry["created_utc"] = TODAY
        entry["registered_utc"] = "1 December 2026"
        with pytest.raises(ValidationError, match="V-18"):
            validate_entry(entry)

    def test_a_hand_built_v3_record_without_the_stamp_is_a_verify_error(self):
        entry = _entry()
        entry["created_utc"] = TODAY
        ok, findings = verify_all(
            registry=Registry(_write_chained([entry])))
        assert ok is False
        assert any("V-18" in f.message for f in findings
                   if f.check == "schema" and f.severity == "error")

    @pytest.mark.parametrize("declared", [1, 2, None])
    def test_a_file_declaring_an_older_version_registers_at_3(
            self, clock, declared):
        """The existing rule, kept: the registry writes the current version
        over whatever the file says, and holds it to the current rules."""
        entry = _entry()
        if declared is None:
            del entry["schema_version"]
        else:
            entry["schema_version"] = declared
        stored = Registry(
            os.path.join(tempfile.mkdtemp(), "registry")).register(entry)
        assert stored["schema_version"] == 3
        assert stored["registered_utc"] == TODAY


class TestOlderRecords:

    def test_v1_and_v2_records_verify_with_warnings_only(self):
        registry = Registry(_write_chained([
            _legacy("H-2026-AC10", 1), _legacy("H-2026-PFR1", 2)]))

        ok, findings = verify_all(registry=registry,
                                  block_registry=BlockRegistry())

        assert ok, [str(f) for f in findings]
        assert [f for f in findings if f.severity == "error"] == []
        assert not any("V-18" in f.message for f in findings)
        # One legacy warning per record and nothing else: no retro-filed or
        # out-of-order warning for a record that carries no stamp.
        warnings = [f for f in findings if f.severity == "warning"]
        assert [(w.check, w.where) for w in warnings] == [
            ("schema", "H-2026-AC10"), ("schema", "H-2026-PFR1")]

    def test_the_legacy_warning_names_the_new_field_not_a_failure(self):
        registry = Registry(_write_chained([_legacy("H-2026-PFR1", 2)]))
        _, findings = verify_all(registry=registry,
                                 block_registry=BlockRegistry())

        (warning,) = [f for f in findings if f.check == "schema"]
        assert warning.severity == "warning"
        assert "schema_version 2" in warning.message
        assert "v2 rules" in warning.message
        assert "Version 3 added registered_utc" in warning.message
        assert "would refuse" not in warning.message
        assert "V-18" not in warning.message
        assert "also satisfies the v3 rules" in warning.message

    def test_a_v1_record_still_says_what_v3_would_refuse(self):
        registry = Registry(_write_chained([_legacy("H-2026-AC10", 1)]))
        _, findings = verify_all(registry=registry,
                                 block_registry=BlockRegistry())

        (warning,) = [f for f in findings if f.check == "schema"]
        assert "would refuse" in warning.message
        assert "V-13" in warning.message and "V-14" in warning.message
        assert "V-18" not in warning.message
        assert "Version 3 added registered_utc" in warning.message

    @pytest.mark.parametrize("version", [1, 2])
    def test_time_checks_fall_back_to_created_utc(self, version):
        """Block ended before the claimed date: HOLDOUT. Block ended after
        it: none. No stamp to compare against, so no retro-filed warning."""
        blocks = _blocks(("V-BEFORE", "2026-06-30"), ("V-AFTER", "2026-08-01"))
        registry = Registry(_write_chained([
            _legacy("H-2026-A", version, blocks=["V-BEFORE"]),
            _legacy("H-2026-B", version, blocks=["V-AFTER"])]))

        _, findings = verify_all(registry=registry, block_registry=blocks)

        holdout = _temporal(findings, "HOLDOUT")
        assert [h.where for h in holdout] == ["H-2026-A"]
        assert "2026-07-22" in holdout[0].message
        assert _temporal(findings, "retro-filed") == []
        assert _temporal(findings, "out of order") == []


# ---------------------------------------------------------------------------
# The report line
# ---------------------------------------------------------------------------

class TestTheReportLine:

    def _render(self, **dates):
        entry = {
            "id": "H-2026-001", "hash": "h0",
            "universe": {"id": "perps"}, "validation_blocks": [],
            "pass_licenses": "A shadow trial.",
            "pass_does_not_establish": "Deployable alpha.",
            "gate": {"statistic": "ic", "combination": "g1",
                     "criteria": {"g1": {"comparator": ">",
                                         "threshold": {"literal": "0.05"}}}},
        }
        entry.update(dates)
        verdict = evaluate_gate(entry, {"ic": ScoredResult("ic", 0.01, 14)})
        lines = render_text(build_report(copy.deepcopy(entry), verdict))
        return [l for l in lines.splitlines() if l.startswith("registered")]

    def test_it_shows_the_stamp_and_the_claim_when_they_differ(self):
        (line,) = self._render(created_utc=OLD_CLAIM, registered_utc=TODAY)
        assert line.startswith("registered : {}".format(TODAY))
        assert OLD_CLAIM in line

    def test_it_shows_one_date_when_they_agree(self):
        (line,) = self._render(created_utc=TODAY, registered_utc=TODAY)
        assert line == "registered : {}".format(TODAY)

    def test_an_older_record_shows_its_created_utc(self):
        (line,) = self._render(created_utc=OLD_CLAIM)
        assert line == "registered : {}".format(OLD_CLAIM)
