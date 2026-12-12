# tests/test_validate.py — Hand-computed tests for entry validation
"""
Phase 0 Build Plan §6 — Validation tests.

Tests V-1 through V-12. Written before implementation.
Each test uses a well-formed base entry and breaks exactly one thing.
"""

import pytest

from proofhouse.core.blocks import BlockRegistry
from proofhouse.schema.validate import validate_entry, ValidationError
from proofhouse.schema.versions import SCHEMA_VERSION


def _make_valid_entry():
    """Return a minimally valid entry that passes all checks."""
    return {
        "schema_version": SCHEMA_VERSION,
        "id": "H-2026-001",
        "created_utc": "2026-08-20T14:03:11Z",
        # Stamped by the registry before it validates (V-18, version 3).
        "registered_utc": "2026-08-20T14:03:11Z",
        "status": "registered",
        "depends_on": [],
        "mechanism": {
            "class": "funding-basis",
            "counterparty": "Leveraged longs paying funding on perpetual contracts",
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
        "universe": {
            "id": "hl-perps-top20",
            "venues": ["hyperliquid"],
            "instruments": "top 20 by OI",
        },
        "feasibility": {
            "min_order_notional_usd": "10",
            "sleeve_range": ["100", "20000"],
            "instruments_held": 8,
            "rebalance_band": "0.15",
        },
        "costs": {"model_ref": "costs/hl-taker-v1"},
        "gate": {
            "statistic": "dsr",
            "combination": "g1 and g2",
            "criteria": {
                "g1": {"comparator": ">", "threshold": {"literal": "0"}},
                "g2": {"comparator": ">=", "threshold": {"literal": "0.95"}},
            },
            "benchmark": "btc-subtraction",
            "benchmark_justification": "BTC subtraction chosen because...",
            "benchmark_sensitivity": ["market-index", "eth-subtraction"],
            "on_pass": "promote-to-live",
            "on_fail": "retire",
        },
        "p_value_sidedness": "one-sided",
        "fdr_method": "by",
        "fdr_method_justification": "Hypotheses share the hl-perps universe and are therefore dependent.",
        "pass_licenses": "A shadow trial on the live sleeve for 6 weeks.",
        "pass_does_not_establish": "Deployable alpha or strategy robustness.",
        "live_gate": {"min_duration_weeks": 6},
        "validation_blocks": [],
        "seam_acknowledged": False,
        "diagnostics": [
            {"name": "mark_dependence", "trigger": ">0.5 → written caveat"},
        ],
        "power_check": {
            "inputs": {"effect_size": "1.2", "blocks": 3},
            "value": {"pending": True, "fill_rule": "power(effect_size, blocks)"},
        },
        "prior_art": [],
    }


def _make_block_registry():
    """Create a block registry with blocks of various segments."""
    reg = BlockRegistry()
    reg.add_block({
        "id": "B-2025-01", "start": "2025-01-01T00:00:00Z",
        "end": "2025-03-01T00:00:00Z", "segment": "E",
        "data_complete": True, "completed_at": "2026-01-01T00:00:00Z",
        "sources": ["node_fills"], "seams": [],
    })
    reg.add_block({
        "id": "B-2025-02", "start": "2025-03-01T00:00:00Z",
        "end": "2025-05-01T00:00:00Z", "segment": "S1",
        "data_complete": True, "completed_at": "2026-01-01T00:00:00Z",
        "sources": ["node_fills"], "seams": [],
    })
    reg.add_block({
        "id": "B-2025-03", "start": "2025-05-01T00:00:00Z",
        "end": "2025-07-01T00:00:00Z", "segment": "V",
        "data_complete": True, "completed_at": "2026-01-01T00:00:00Z",
        "sources": ["node_fills"], "seams": [],
    })
    reg.add_block({
        "id": "B-2025-04", "start": "2025-07-01T00:00:00Z",
        "end": "2025-09-01T00:00:00Z", "segment": "R",
        "data_complete": True, "completed_at": "2026-01-01T00:00:00Z",
        "sources": ["node_fills"], "seams": [],
    })
    return reg


class TestValidation:
    """V-1 through V-12: schema validators and behavioral checks."""

    def test_valid_entry_passes(self):
        """A well-formed entry passes all checks."""
        entry = _make_valid_entry()
        validate_entry(entry)  # Should not raise

    def test_v1_benchmark_counterparty_rejected(self):
        """V-1: counterparty using benchmark language → rejected.

        'buy-and-hold investors underperform' identifies a performance
        comparison, not who loses money.
        """
        entry = _make_valid_entry()
        entry["mechanism"]["counterparty"] = "buy-and-hold investors underperform"

        with pytest.raises(ValidationError, match="V-1"):
            validate_entry(entry)

    def test_v1_valid_counterparty_accepted(self):
        """V-1 complement: a specific counterparty passes."""
        entry = _make_valid_entry()
        entry["mechanism"]["counterparty"] = (
            "Leveraged longs paying carry via funding rate"
        )
        validate_entry(entry)  # Should not raise

    def test_v2_parameter_list_rejected(self):
        """V-2: parameters with a list value → rejected.

        {k: [10,12,14]} is a grid search, which is unregisterable.
        """
        entry = _make_valid_entry()
        entry["signal"]["parameters"] = {"k": [10, 12, 14]}

        with pytest.raises(ValidationError, match="V-2"):
            validate_entry(entry)

    def test_v2_scalar_parameter_accepted(self):
        """V-2 complement: {k: 12} → accepted."""
        entry = _make_valid_entry()
        entry["signal"]["parameters"] = {"k": 12}
        validate_entry(entry)

    def test_v3_no_combination_rejected(self):
        """V-3: Entry with no gate.combination → rejected, no default applied."""
        entry = _make_valid_entry()
        entry["gate"]["combination"] = None

        with pytest.raises(ValidationError, match="V-3"):
            validate_entry(entry)

    def test_v3_empty_combination_rejected(self):
        """V-3: Empty string combination also rejected."""
        entry = _make_valid_entry()
        entry["gate"]["combination"] = ""

        with pytest.raises(ValidationError, match="V-3"):
            validate_entry(entry)

    def test_v4_derived_threshold_v_segment_rejected(self):
        """V-4 / E2: threshold.derived.source_blocks containing segment-V → rejected.

        segment E or S1 → accepted.
        """
        entry = _make_valid_entry()
        entry["gate"]["criteria"] = {
            "g1": {
                "comparator": ">",
                "threshold": {
                    "derived": {
                        "formula": "0.5 * median(sigma)",
                        "source_blocks": ["B-2025-03"],  # segment V
                    }
                },
            },
        }
        block_reg = _make_block_registry()

        with pytest.raises(ValidationError, match="V-4"):
            validate_entry(entry, block_registry=block_reg)

    def test_v4_derived_threshold_e_segment_accepted(self):
        """V-4 complement: source_blocks with segment E → accepted."""
        entry = _make_valid_entry()
        entry["gate"]["criteria"] = {
            "g1": {
                "comparator": ">",
                "threshold": {
                    "derived": {
                        "formula": "0.5 * median(sigma)",
                        "source_blocks": ["B-2025-01"],  # segment E
                    }
                },
            },
        }
        block_reg = _make_block_registry()
        validate_entry(entry, block_registry=block_reg)

    def test_v5_tie_handling_rejected(self):
        """V-5: tie_handling key present → rejected.

        The field does not exist; the comparator carries tie semantics.
        """
        entry = _make_valid_entry()
        entry["gate"]["tie_handling"] = "fail"

        with pytest.raises(ValidationError, match="V-5"):
            validate_entry(entry)

    def test_v5_tie_handling_top_level_rejected(self):
        """V-5: tie_handling at top level also rejected."""
        entry = _make_valid_entry()
        entry["tie_handling"] = "fail"

        with pytest.raises(ValidationError, match="V-5"):
            validate_entry(entry)

    def test_v6_pass_licenses_too_long_rejected(self):
        """V-6: pass_licenses of 201 chars → rejected."""
        entry = _make_valid_entry()
        entry["pass_licenses"] = "x" * 201

        with pytest.raises(ValidationError, match="V-6"):
            validate_entry(entry)

    def test_v6_pass_licenses_200_accepted(self):
        """V-6 complement: exactly 200 chars → accepted."""
        entry = _make_valid_entry()
        entry["pass_licenses"] = "x" * 200
        validate_entry(entry)

    def test_v7_benchmark_sensitivity_one_entry_rejected(self):
        """V-7: benchmark_sensitivity with 1 entry → rejected; 2 → accepted."""
        entry = _make_valid_entry()
        entry["gate"]["benchmark_sensitivity"] = ["market-index"]

        with pytest.raises(ValidationError, match="V-7"):
            validate_entry(entry)

    def test_v7_benchmark_sensitivity_two_accepted(self):
        """V-7 complement: 2 entries → accepted."""
        entry = _make_valid_entry()
        entry["gate"]["benchmark_sensitivity"] = ["market-index", "eth-subtraction"]
        validate_entry(entry)

    def test_v8_validation_blocks_e_segment_rejected(self):
        """V-8: validation_blocks referencing a segment-E block → rejected."""
        entry = _make_valid_entry()
        entry["validation_blocks"] = ["B-2025-01"]  # segment E
        block_reg = _make_block_registry()

        with pytest.raises(ValidationError, match="V-8"):
            validate_entry(entry, block_registry=block_reg)

    def test_v8_validation_blocks_v_segment_accepted(self):
        """V-8 complement: segment-V or R block → accepted."""
        entry = _make_valid_entry()
        entry["validation_blocks"] = ["B-2025-04"]  # segment R
        block_reg = _make_block_registry()
        validate_entry(entry, block_registry=block_reg)

    def test_v9_depends_on_nonexistent_rejected(self):
        """V-9: depends_on referencing a nonexistent entry → rejected."""
        entry = _make_valid_entry()
        entry["depends_on"] = ["H-2026-999"]

        with pytest.raises(ValidationError, match="V-9"):
            validate_entry(entry, existing_entries={})

    def test_v9_depends_on_existing_accepted(self):
        """V-9 complement: referencing an existing entry → accepted."""
        entry = _make_valid_entry()
        entry["depends_on"] = ["H-2026-000"]
        existing = {"H-2026-000": {"id": "H-2026-000"}}
        validate_entry(entry, existing_entries=existing)

    def test_v10_pending_without_fill_rule_rejected(self):
        """V-10: power_check.value.pending=True without fill_rule → rejected."""
        entry = _make_valid_entry()
        entry["power_check"] = {
            "inputs": {"effect_size": "1.2"},
            "value": {"pending": True, "fill_rule": None},
        }

        with pytest.raises(ValidationError, match="V-10"):
            validate_entry(entry)

    def test_v10_pending_with_fill_rule_accepted(self):
        """V-10 complement: pending with fill_rule → accepted."""
        entry = _make_valid_entry()
        entry["power_check"] = {
            "inputs": {"effect_size": "1.2"},
            "value": {"pending": True, "fill_rule": "power(effect_size, blocks)"},
        }
        validate_entry(entry)

    def test_e3_diagnostics_isolation(self):
        """E3: gate criteria sharing a name with a diagnostic → rejected.

        Enforced structurally: the verdict function must not receive
        the diagnostics block.
        """
        entry = _make_valid_entry()
        entry["diagnostics"] = [{"name": "g1", "trigger": ">0.5"}]
        # g1 is also a gate criterion name

        with pytest.raises(ValidationError, match="E3"):
            validate_entry(entry)

    def test_e5_pass_does_not_establish_missing_rejected(self):
        """E5: pass_does_not_establish missing → rejected."""
        entry = _make_valid_entry()
        entry["pass_does_not_establish"] = ""

        with pytest.raises(ValidationError, match="E5"):
            validate_entry(entry)

    def test_multiple_errors_collected(self):
        """Multiple violations are all collected and reported together."""
        entry = _make_valid_entry()
        entry["gate"]["combination"] = None  # V-3
        entry["pass_licenses"] = ""  # V-6
        entry["pass_does_not_establish"] = ""  # E5
        entry["gate"]["benchmark_sensitivity"] = []  # V-7

        with pytest.raises(ValidationError) as exc_info:
            validate_entry(entry)

        assert len(exc_info.value.errors) >= 4

    def test_v11_missing_schema_version_rejected(self):
        """V-11: missing schema_version → rejected."""
        entry = _make_valid_entry()
        del entry["schema_version"]

        with pytest.raises(ValidationError, match="V-11"):
            validate_entry(entry)

    def test_v11_future_schema_version_rejected(self):
        """V-11: schema_version from a newer proofhouse → rejected."""
        entry = _make_valid_entry()
        entry["schema_version"] = 999

        with pytest.raises(ValidationError, match="V-11"):
            validate_entry(entry)

    def test_v11_current_schema_version_accepted(self):
        """V-11 complement: the version this build writes → accepted."""
        entry = _make_valid_entry()
        entry["schema_version"] = SCHEMA_VERSION
        validate_entry(entry)

    def test_v11_legacy_schema_version_1_accepted(self):
        """V-11 complement: a record from schema version 1 is still readable.

        Legacy compatibility, so the literal stays a literal. What v1 is and
        is not held to is pinned in tests/test_schema_v2.py.
        """
        entry = _make_valid_entry()
        entry["schema_version"] = 1
        validate_entry(entry)

    def test_v12_sleeve_range_not_list_rejected(self):
        """V-12: sleeve_range as a scalar → rejected."""
        entry = _make_valid_entry()
        entry["feasibility"]["sleeve_range"] = "100"

        with pytest.raises(ValidationError, match="V-12"):
            validate_entry(entry)

    def test_v12_sleeve_range_inverted_rejected(self):
        """V-12: sleeve_range where min > max → rejected."""
        entry = _make_valid_entry()
        entry["feasibility"]["sleeve_range"] = ["20000", "100"]

        with pytest.raises(ValidationError, match="V-12"):
            validate_entry(entry)

    def test_v12_sleeve_range_valid_accepted(self):
        """V-12 complement: valid 2-element decimal string list → accepted."""
        entry = _make_valid_entry()
        entry["feasibility"]["sleeve_range"] = ["100", "20000"]
        validate_entry(entry)

    def test_v2_string_range_rejected(self):
        """V-2: string range like '10..14' → rejected."""
        entry = _make_valid_entry()
        entry["signal"]["parameters"] = {"k": "10..14"}

        with pytest.raises(ValidationError, match="V-2"):
            validate_entry(entry)

    def test_e3_limitation_documented(self):
        """E3 limitation: different name referencing diagnostic value → NOT caught.

        Phase 0 limitation: E3 only catches name collisions. True structural
        isolation requires the gate evaluation engine (Phase 2).
        This test documents the limitation.
        """
        entry = _make_valid_entry()
        entry["diagnostics"] = [{"name": "mark_dependence", "trigger": ">0.5"}]
        # Gate criterion 'g1' has a different name than diagnostic 'mark_dependence'
        # so E3 does not catch this case — but it could still read the value
        # in practice. This is the documented Phase 0 limitation.
        validate_entry(entry)  # Should pass (limitation)


class TestV15FiniteThresholds:
    """V-15 — added by the Phase 2 audit, 2026-08-18.

    A non-finite threshold fails invisibly rather than loudly. `-inf` is the
    dangerous one: it passes unconditionally and leaves a record that reads as
    a legitimate verdict. core/gate.py is the authoritative check; this exists
    so the problem surfaces at registration rather than after a validation
    block has been spent.
    """

    def _entry_with_threshold(self, literal):
        import copy
        import os
        import yaml
        here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        with open(os.path.join(here, "fixtures",
                               "agentcopy_v10_ic_gate.yaml")) as fh:
            entry = yaml.safe_load(fh)
        entry = copy.deepcopy(entry)
        entry["gate"]["criteria"]["g1"]["threshold"]["literal"] = literal
        return entry

    def test_non_finite_literals_are_refused(self):
        from proofhouse.schema.validate import validate_entry, ValidationError

        for literal in ["-inf", "inf", "nan", "NaN", "Infinity", "1e400"]:
            try:
                validate_entry(self._entry_with_threshold(literal))
            except ValidationError as exc:
                assert "V-15" in str(exc), literal
            else:
                raise AssertionError(
                    "threshold {!r} was accepted at registration".format(
                        literal))

    def test_a_non_numeric_literal_is_refused(self):
        from proofhouse.schema.validate import validate_entry, ValidationError

        try:
            validate_entry(self._entry_with_threshold("about 0.05"))
        except ValidationError as exc:
            assert "V-15" in str(exc)
        else:
            raise AssertionError("non-numeric threshold was accepted")

    def test_finite_literals_still_validate(self):
        from proofhouse.schema.validate import validate_entry

        validate_entry(self._entry_with_threshold("0.05"))
        validate_entry(self._entry_with_threshold("-0.5"))
        validate_entry(self._entry_with_threshold("0"))


class TestV16ClusteringUnitDeclared:
    """V-16 — an icc without a declared clustering unit is uncheckable.

    icc=0.067 within a trading day and icc=0.067 within an instrument are
    different claims about the world and license different designs. The
    number alone does not say which.

    Declared as an input rather than inferred from prose. H-2026-PFR1's unit
    is currently recoverable only by reading a diagnostic's name
    (intra_date_icc_realized) and a statistic's (clustered_t_stat) — an
    inference, and one that gets harder to make as the record ages.
    """

    def _entry(self, inputs):
        entry = _make_valid_entry()
        entry["power_check"] = {
            "inputs": inputs,
            "value": {
                "pending": True,
                "fill_rule": ("power_events(effect_ratio, n_events, "
                              "n_clusters, icc, prior_trials)"),
            },
        }
        return entry

    NUMERIC = {"effect_ratio": "0.1361", "n_events": 950, "n_clusters": 279,
               "icc": "0.067", "prior_trials": 4}

    def test_power_events_without_a_clustering_unit_is_rejected(self):
        with pytest.raises(ValidationError) as exc:
            validate_entry(self._entry(dict(self.NUMERIC)),
                           block_registry=_make_block_registry())
        assert "V-16" in str(exc.value)

    def test_a_blank_clustering_unit_is_not_a_declaration(self):
        with pytest.raises(ValidationError) as exc:
            validate_entry(
                self._entry(dict(self.NUMERIC, clustering_unit="   ")),
                block_registry=_make_block_registry())
        assert "V-16" in str(exc.value)

    def test_a_declared_unit_passes(self):
        validate_entry(
            self._entry(dict(self.NUMERIC, clustering_unit="trading date")),
            block_registry=_make_block_registry())

    def test_the_sharpe_rule_needs_no_clustering_unit(self):
        """V-16 must fire only where an icc exists to be interpreted."""
        entry = _make_valid_entry()
        entry["power_check"] = {
            "inputs": {"effect_size": "0.5", "blocks": 3, "prior_trials": 14},
            "value": {"pending": True,
                      "fill_rule": "power(effect_size, blocks, prior_trials)"},
        }
        validate_entry(entry, block_registry=_make_block_registry())


class TestV17FeasibilityIsExecutable:
    """The schema collected every input eval/costs needs and ran none of them.

    An entry could register declaring a 1% rebalance band while its smallest
    possible trade was 12.5% of a position. Parent plan §2 named this failure
    directly: "a strategy whose edge is real but smaller than the
    quantization drag at the intended sleeve size — feasibility, not
    statistics."
    """

    def _entry(self, sleeve, held, min_order, band):
        entry = _make_valid_entry()
        entry["feasibility"] = {
            "min_order_notional_usd": min_order,
            "sleeve_range": sleeve,
            "instruments_held": held,
            "rebalance_band": band,
        }
        return entry

    def test_infeasible_at_every_declared_size_is_refused(self):
        """$2,000 over 25 instruments is $80 a position, so a $10 order is
        12.5% of one. A 1% band cannot be honoured at any size in range."""
        with pytest.raises(ValidationError) as exc:
            validate_entry(self._entry(["2000", "2000"], 25, "10", "0.01"),
                           block_registry=_make_block_registry())

        message = str(exc.value)
        assert "V-17" in message
        assert "12.5%" in message

    def test_feasible_only_at_the_top_of_the_range_is_allowed(self):
        """sleeve_range is a RANGE. A design infeasible at $2,000 and fine at
        $200,000 is not broken — it has a minimum size, and refusing it would
        reject legitimate work."""
        validate_entry(self._entry(["2000", "200000"], 25, "10", "0.01"),
                       block_registry=_make_block_registry())

    def test_a_comfortably_feasible_entry_passes(self):
        validate_entry(self._entry(["100000", "200000"], 8, "10", "0.15"),
                       block_registry=_make_block_registry())

    def test_a_band_exactly_equal_to_one_increment_passes(self):
        """$20,000 over 25 instruments is $800; a $10 order is 1.25% of a
        position. A band of exactly 1.25% is one whole increment, which is
        the boundary and is executable."""
        validate_entry(self._entry(["20000", "20000"], 25, "10", "0.0125"),
                       block_registry=_make_block_registry())

    def test_a_malformed_feasibility_block_is_not_this_validators_error(self):
        """Shape problems belong to V-12 and the required-field checks. This
        validator only speaks to coherence between well-formed numbers, and
        must not turn a missing field into a confusing feasibility message."""
        entry = _make_valid_entry()
        entry["feasibility"] = {"sleeve_range": ["100", "20000"]}
        try:
            validate_entry(entry, block_registry=_make_block_registry())
        except ValidationError as exc:
            assert "V-17" not in str(exc.value)


class TestUnquotedValues:
    """Values YAML reads as numbers with a decimal point, or as dates.

    The hashed form refuses floats and cannot store date objects, so these
    used to reach `register` as a traceback from the hashing code. They are
    listed with the other refusals instead, every one at once, with the path
    and the fix. Not a numbered rule: they were always refused, by the crash.
    """

    def test_floats_are_listed_with_their_paths(self):
        entry = _make_valid_entry()
        entry["mechanism"]["expected_effect_size"] = 0.5
        entry["gate"]["criteria"]["g1"]["threshold"]["literal"] = 0.05
        with pytest.raises(ValidationError) as exc:
            validate_entry(entry, block_registry=_make_block_registry())
        text = "\n".join(exc.value.errors)
        assert "mechanism.expected_effect_size" in text
        assert "gate.criteria.g1.threshold.literal" in text
        assert '"0.05"' in text
        assert '"0.5"' in text
        assert not any(e.startswith("V-19") for e in exc.value.errors)

    def test_list_positions_are_named(self):
        entry = _make_valid_entry()
        entry["feasibility"]["sleeve_range"] = ["100", 2000.5]
        with pytest.raises(ValidationError) as exc:
            validate_entry(entry, block_registry=_make_block_registry())
        assert any("feasibility.sleeve_range[1]" in e
                   for e in exc.value.errors)

    def test_dates_and_times_are_listed(self):
        import datetime as dt
        entry = _make_valid_entry()
        entry["created_utc"] = dt.datetime(2026, 8, 20, 14, 3, 11,
                                           tzinfo=dt.timezone.utc)
        entry["mechanism"]["expected_decay"] = dt.date(2026, 1, 1)
        with pytest.raises(ValidationError) as exc:
            validate_entry(entry, block_registry=_make_block_registry())
        text = "\n".join(exc.value.errors)
        assert "created_utc" in text
        assert '"2026-08-20T14:03:11Z"' in text
        assert "mechanism.expected_decay" in text
        assert '"2026-01-01"' in text

    def test_ints_bools_nulls_and_lists_are_not_flagged(self):
        entry = _make_valid_entry()
        entry["signal"]["parameters"] = {"k": 12, "flag": True}
        entry["seam_acknowledged"] = False
        entry["mechanism"]["expected_decay"] = None
        entry["prior_art"] = []
        validate_entry(entry, block_registry=_make_block_registry())

    def test_helper_returns_nothing_for_a_clean_entry(self):
        from proofhouse.schema.validate import unquoted_value_errors
        assert unquoted_value_errors(_make_valid_entry()) == []


class TestSleeveRangeMayBeLeftOut:
    """V-12 holds for any value given; the field itself is optional."""

    def test_template_default_does_not_fail_v12(self):
        from proofhouse.schema.models import make_entry_template
        entry = _make_valid_entry()
        entry["feasibility"]["sleeve_range"] = (
            make_entry_template()["feasibility"]["sleeve_range"])
        validate_entry(entry, block_registry=_make_block_registry())

    def test_left_out_or_null_passes(self):
        entry = _make_valid_entry()
        del entry["feasibility"]["sleeve_range"]
        validate_entry(entry, block_registry=_make_block_registry())
        entry["feasibility"]["sleeve_range"] = None
        validate_entry(entry, block_registry=_make_block_registry())

    @pytest.mark.parametrize("bad", [[], ["100"], ["1", "2", "3"], "100"])
    def test_malformed_still_refused_and_says_it_may_be_left_out(self, bad):
        entry = _make_valid_entry()
        entry["feasibility"]["sleeve_range"] = bad
        with pytest.raises(ValidationError) as exc:
            validate_entry(entry, block_registry=_make_block_registry())
        v12 = [e for e in exc.value.errors if e.startswith("V-12")]
        assert v12
        assert "leave it out" in v12[0]
