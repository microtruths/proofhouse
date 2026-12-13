# proofhouse.core.versions — is the stored entry the one the record names?
"""
A stored entry edited by hand and left with its old `hash` is refused
everywhere (Registry.get_entry). An editor who also rebuilds the `hash` of
the last entry in the chain leaves a chain that verifies. What still shows
the edit is every record that named the entry's version before it:

  - a fill records `entry_hash_before` (the entry as it stood) and
    `entry_hash_after` (composed with the fill);
  - an eval, subperiod or failed row records `entry_hash`, the version the
    run measured;
  - a gate or replay row records `entry_hash`, the version the verdict was
    rendered against.

This module compares the stored entry with those records. After any fill,
eval or gate is recorded for an entry, an edit-and-rehash of its stored
file no longer matches them. An edit made before any of those was recorded
leaves nothing for these checks to see; version control is the check then.

The composition is the one `gate` and `report` use: the stored entry with
its fills applied in order (fill.compose_filled_entry), hashed with the
chain's content hash.
"""

from proofhouse.chain.chain import check_record_hash
from proofhouse.chain.hashing import content_hash
from proofhouse.core.fill import compose_filled_entry

# Row kinds that record the version of the entry they used.
_VERSIONED_KINDS = frozenset({"eval", "subperiod", "failed", "gate",
                              "maintenance"})

_RESTORE = ("Restore the stored file from version control, and make any "
            "change to an entry with `proofhouse amend`.")


def composed_hash(entry, fills):
    """The hash of the stored entry composed with these fills."""
    composed = compose_filled_entry(entry, fills)
    return content_hash(composed)


def entry_versions(entry, fills):
    """Every version the stored entry, as it stands, can be named by.

    The stored hash, and the hash of the entry composed with each prefix of
    its fills, all computed now from the stored file. None of them is read
    from a record.
    """
    fills = list(fills or [])
    versions = [entry.get("hash")]
    for count in range(1, len(fills) + 1):
        versions.append(composed_hash(entry, fills[:count]))
    return [v for v in versions if v]


def changed_after_fill(entry, fills):
    """A message if the stored entry is not the one its fills were made on.

    The first fill recorded the entry as it stood (`entry_hash_before`);
    when that differs from the stored hash, the file changed after the fill.
    For a fill record with no `entry_hash_before`, the stored entry composed
    with every fill must hash to the latest fill's `entry_hash_after`.

    Returns None when they agree, when there are no fills, or when the
    stored entry no longer matches even its own hash (that is reported as
    an edited entry elsewhere).
    """
    fills = list(fills or [])
    if not fills or not check_record_hash(entry)[0]:
        return None
    entry_id = entry.get("id")
    stored = entry.get("hash")
    first = fills[0]
    before = first.get("entry_hash_before")
    if before:
        if before == stored:
            return None
        return (
            "Entry {}: the stored file was changed after fill {} was "
            "recorded, even though its own hash matches. Fill {} recorded the "
            "entry as version {}, and the stored file is now version {}. "
            "{}".format(entry_id, first.get("fill_id"), first.get("fill_id"),
                        before, stored, _RESTORE))
    latest = fills[-1]
    recorded = latest.get("entry_hash_after")
    if not recorded:
        return None
    actual = composed_hash(entry, fills)
    if actual == recorded:
        return None
    return (
        "Entry {}: the stored file was changed after fill {} was recorded, "
        "even though its own hash matches. Composed with its fills it is "
        "version {}, and fill {} recorded version {}. {}".format(
            entry_id, latest.get("fill_id"), actual, latest.get("fill_id"),
            recorded, _RESTORE))


def rows_naming_other_versions(entry, fills, ledger_rows):
    """Messages for ledger rows of this entry that name another version.

    A row that carries `entry_hash` must name the stored entry's hash, a
    version the stored entry composed with its fills hashes to, or a
    version one of its fills recorded. A row with no `entry_hash` was
    written before rows carried one and is not checked.
    """
    if not check_record_hash(entry)[0]:
        return []
    entry_id = entry.get("id")
    fills = list(fills or [])
    known = set(entry_versions(entry, fills))
    for record in fills:
        for key in ("entry_hash_after",):
            if record.get(key):
                known.add(record[key])
    messages = []
    for row in ledger_rows or []:
        if row.get("registry_ref") != entry_id:
            continue
        if row.get("kind") not in _VERSIONED_KINDS:
            continue
        recorded = row.get("entry_hash")
        if not recorded or recorded in known:
            continue
        messages.append((row.get("run_id"), (
            "Entry {}: {} run {} recorded entry version {}, which is neither "
            "the stored entry's hash ({}) nor a version its fills recorded. "
            "The stored file was changed after that run was recorded, even "
            "though its own hash matches. {}".format(
                entry_id, row.get("kind"), row.get("run_id"), recorded,
                entry.get("hash"), _RESTORE))))
    return messages


def first_problem(entry, fills, ledger_rows):
    """The first message from either check, or None."""
    message = changed_after_fill(entry, fills)
    if message:
        return message
    rows = rows_naming_other_versions(entry, fills, ledger_rows)
    return rows[0][1] if rows else None
