# proofhouse.core.lineage — a successor may not re-measure its line's data
"""
BACKLOG D-14. Found by the 2026-12-01 stranger-agent test.

A parent was evaluated at stage 2 on its validation block and gated. It was
amended to a successor with a lowered threshold and `validation_blocks: []`,
which is what the amend refusal tells you to do. The successor then ran a
stage-2 eval on the same data file and `gate` rendered a decision-grade
verdict. The runner only checked the blocks an entry declared, so an entry
that declared none was checked against nothing, and nothing tied the data
the adapter loaded to any block.

Two refusals close that route:

  1. An entry that declares no validation block, and whose line of descent
     has already measured data, cannot run a stage-2 eval or be gated.
  2. A stage-2 eval whose data hash, or whose values hash, equals the one
     recorded by a measured ancestor's stage-2 eval is refused, even under a
     fresh block name.

A MEASURED ANCESTOR is an entry reachable through `depends_on`, at any
depth, with a `gate` row or a stage-2 `eval` row in the ledger. An eval row
with no stage counts as stage 2, the conservative reading the ledger
already uses. Stage-1 rows, `subperiod` rows and `maintenance` rows do not
make an ancestor measured.

THE LIMIT. The tool compares two hashes: one of the file's text, and one of
the data the adapter returned to the run (adapters.values), so a file that
gives the run the same data is caught however it is typed: rows reordered,
other line endings, trailing zeros, scientific notation, a leading `+`,
extra spaces, quoted cells, blank lines, columns swapped, an extra column
the adapter does not read, trailing commas, digits past what a float holds.
These still give new hashes: any value changed, a row dropped or added, the
dates typed in another format, or an adapter that loads a different slice
of the same file. Nothing ties a block's name to a file. This closes the
careless route and the tempting one, not a determined one. Rows written
before the values hash existed are compared on the text hash alone.

Both refusals are reads. They run before any block is consumed and before
any ledger row or manifest is written, so a refused run costs nothing.
"""


class RemeasureRefused(ValueError):
    """A run or a verdict would re-measure data its own line already measured.

    A ValueError, so eval scripts that already catch the runner's refusals
    catch this one too. Nothing is consumed or recorded when it is raised.
    """


def lineage_of(entry, registry=None):
    """Every entry id this entry descends from.

    With the registry, the whole line of descent at any depth. Without it,
    only the direct parents the entry itself names, which is all a caller
    holding one entry can see.
    """
    parents = set(entry.get("depends_on") or [])
    if registry is None:
        return parents
    return parents | set(registry.ancestor_ids(entry))


def is_measurement(row):
    """Whether a ledger row is a measurement of data that counts as spent.

    A `gate` row, or an `eval` row at stage 2. An eval row with no stage is
    read as stage 2: rows from before stages existed were all validation
    runs, and the cautious reading is the one that refuses.
    """
    kind = row.get("kind")
    if kind == "gate":
        return True
    if kind == "eval":
        return row.get("stage") in (None, 2, "2")
    return False


def ancestor_measurements(entry, ledger_rows, registry=None):
    """The measurement rows recorded by this entry's line of descent."""
    lineage = lineage_of(entry, registry)
    if not lineage:
        return []
    return [r for r in ledger_rows
            if r.get("registry_ref") in lineage and is_measurement(r)]


def _describe(rows):
    """'H-P (eval run R-000002, gate run R-000003)' for each ancestor."""
    by_entry = {}
    for row in rows:
        by_entry.setdefault(row.get("registry_ref"), []).append(
            "{} run {}".format(row.get("kind"), row.get("run_id")))
    return "; ".join("{} ({})".format(entry_id, ", ".join(runs))
                     for entry_id, runs in sorted(by_entry.items()))


def same_data_rows(measured, data_hash, data_values_hash=None):
    """The ancestors' stage-2 eval rows that recorded the same data.

    The same data means the same text hash, or the same values hash. A row
    from before the values hash existed has none and is compared on the
    text hash alone.
    """
    def same(row):
        if data_hash and row.get("data_hash") == data_hash:
            return True
        return bool(data_values_hash
                    and row.get("data_values_hash") == data_values_hash)

    return [r for r in measured if r.get("kind") == "eval" and same(r)]


def _hashes(data_hash, data_values_hash):
    """'data hash X' or 'data hash X (values hash Y)'."""
    if data_values_hash:
        return "data hash {} (values hash {})".format(
            data_hash, data_values_hash)
    return "data hash {}".format(data_hash)


def refuse_remeasure(entry, data_hash, ledger_rows, registry=None,
                     data_values_hash=None):
    """Refuse a stage-2 eval that would re-measure the line's data.

    Called by `run_eval` for every stage-2 run, after the data hash is known
    and before any block is consumed. `data_values_hash` is the hash of the
    data the adapter returned, when there is one; either hash matching
    refuses.

    Raises:
        RemeasureRefused: The entry declares no validation block and its line
            has measured data, or the data hash or values hash equals the
            one an ancestor's stage-2 eval recorded.
    """
    entry_id = entry.get("id")
    blocks = list(entry.get("validation_blocks") or [])
    measured = ancestor_measurements(entry, ledger_rows, registry)
    if not measured:
        return

    if not blocks:
        raise RemeasureRefused(
            "Entry {} declares no validation block, and its line of descent "
            "has already measured data: {}. A stage-2 eval that spends no "
            "block could be a second look at that data, and the tool cannot "
            "tell. Nothing was consumed or recorded. To validate this change, "
            "amend {} to a successor that declares a validation block its "
            "line has not measured, ideally one that postdates the change. To "
            "look at the data again without a verdict, run at stage 1 or log "
            "it with `proofhouse explore`; both count as trials.".format(
                entry_id, _describe(measured), entry_id))

    same = same_data_rows(measured, data_hash, data_values_hash)
    if same:
        raise RemeasureRefused(
            "Entry {} would record {}, and its line of descent already "
            "measured the same data at stage 2: {}. The tool compares a hash "
            "of the file's text and a hash of the data the run reads, and one "
            "of them matches. A new block name over the same data is still the same "
            "data, so a verdict on it would be a second look at data the line "
            "already judged. Nothing was consumed or recorded; block(s) {} "
            "remain unspent. Validate on data the line has not measured. If "
            "this file also holds data the line has not measured, give the "
            "run a file that holds only the new block's data: the tool "
            "compares whole files, and cannot see which part of one a run "
            "reads.".format(
                entry_id, _hashes(data_hash, data_values_hash),
                _describe(same), blocks))


def refuse_unbound_gate(entry, eval_row, ledger_rows, registry=None):
    """Refuse a verdict that would rest on data the line already measured.

    Called by `run_gate` before the verdict is rendered. Covers a source eval
    recorded before `refuse_remeasure` existed, or written some other way.

    Raises:
        RemeasureRefused: The entry declares no validation block and its line
            has measured data, or the source eval recorded the same data hash
            or values hash as an ancestor's stage-2 eval.
    """
    entry_id = entry.get("id")
    blocks = list(entry.get("validation_blocks") or [])
    measured = ancestor_measurements(entry, ledger_rows, registry)
    if not measured:
        return

    if not blocks:
        raise RemeasureRefused(
            "Entry {} declares no validation block, and its line of descent "
            "has already measured data: {}. Its eval run {} spent no block, "
            "so a verdict on it could be a second look at that data, and the "
            "tool cannot tell. No verdict was rendered or recorded. To "
            "validate this change, amend {} to a successor that declares a "
            "validation block its line has not measured.".format(
                entry_id, _describe(measured), eval_row.get("run_id"),
                entry_id))

    same = same_data_rows(measured, eval_row.get("data_hash"),
                          eval_row.get("data_values_hash"))
    if same:
        raise RemeasureRefused(
            "Eval run {} of entry {} recorded {}, and its line of descent "
            "already measured the same data at stage 2: {}. A verdict on it "
            "would be a second look at data the line already judged. No "
            "verdict was rendered or recorded.".format(
                eval_row.get("run_id"), entry_id,
                _hashes(eval_row.get("data_hash"),
                        eval_row.get("data_values_hash")),
                _describe(same)))
