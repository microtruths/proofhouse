# Changelog

## 0.2.0

The first numbered release. The record format is unchanged (schema version
3), and a registry written by 0.1.0 verifies the same under 0.2.0, except
for the differences noted under `verify` below and the new warnings listed
under Integrity fixes.

### Install name

The package's install name is now `proofhouse-prereg`. The command and the
Python module are still `proofhouse`. The name `proofhouse` on PyPI belongs
to a different project.

### New

- `proofhouse demo` writes a worked example into the current directory with
  its artifact pinned. No clone is needed. `--example prompts` writes a
  second example that has nothing to do with trading: one prompt against
  another on a held-out test set. `--list` lists the examples.
- `proofhouse template hypothesis|block|eval-script` writes a commented
  starter file.
- `proofhouse pin <file>` prints the `signal.implementation` block for an
  artifact file.
- `PairedScoresAdapter`, for data that is two scores per item.
- The failure catalog ships inside the package.
- `proofhouse --version`.

### Changed

- A missing, empty or unreadable input file, a directory, or a file that is
  not YAML now gives one plain line and exit 1 from `blocks add`, `register`
  and `amend`. Before, each gave a Python traceback.
- `register` and `amend` list every unquoted decimal and date in an entry,
  each with the fix. Before, the first one raised an exception.
- A block file may write its dates without quotes; they are stored as text.
  Before, such a block was accepted and `blocks list` then failed for good.
- `blocks add` refuses a block with no `id`, `segment`, `start` or `end`.
  This is the one new refusal.
- `status` says `SPENT` or `unspent` for a validation block. Before, it
  printed `status=available` for a spent one.
- `gate` and `report` print a pass mark as the entry wrote it (`0.05`, not
  `0.050000000000000003`). The recorded value is unchanged.
- The refusal of a second eval points at `proofhouse report`, or at
  `proofhouse gate` when no verdict exists yet, and cites rule E4.
- `report`, `gate`, `fill`, `amend` and `screen` refuse a stored entry that
  was edited by hand after registration (see Integrity fixes).
- The refusal of a second gate names the command that re-renders a verdict
  (`proofhouse gate <id> --replay`).
- The quick start's `run_eval.py` reports a data file it cannot read in
  one line, before anything is spent.
- `verify` checks failure-catalog citations against the packaged catalog
  when the project has none of its own, and says in one line that it did.
  Citations that an earlier version reported as UNCHECKED are now checked.
  A `--catalog` path that does not exist is an error.
- The examples moved from `examples/` to `proofhouse/data/examples/`, and
  both `start_demo.py` scripts are gone; `proofhouse demo` replaces them.
- A validation run that fails after its block is spent now counts as a
  trial: it leaves a `failed` ledger row. Trial counts can only rise.
- `verify` has new warnings: a failed run; a validation block read by an
  entry with no row saying so; a validation block that counts more runs by
  an entry than the ledger holds rows for; a validation run on blocks that
  `explore` rows logged first; the same values measured at stage 2 by two
  unrelated entries; two validation or reserve blocks over the same dates
  and source. A registry written earlier may show some of them. It has one
  new error: a stored entry edited and re-hashed after a fill, an eval or a
  gate was recorded for it. Records without the fields these read are not
  checked.
- `run_eval` writes one line to stderr when a run fails after spending its
  blocks, naming the failed run, and sets its id on the exception as
  `proofhouse_failed_run_id`. The shipped eval scripts print `FAILED:` with
  that id instead of `REFUSED:`.
- `report` on an entry that descends from others prints a lineage section.
- `proofhouse fill` records the fill at the same time the filled entry
  carries, so the entry composed with its fills always reproduces the
  recorded version. `FillLog.record`, `BlockRegistry.consume_block`,
  `BlockRegistry.acknowledge_consumption` and `bind_verdict` gain optional
  keyword arguments (`ts_utc`, `count_run`, `unrecorded_runs`,
  `entry_versions`); existing calls work as before.
- Eval rows and manifests record two new fields when they have a value,
  `entry_hash` and `data_values_hash`. Older rows and manifests verify as
  before. A block's consumption record gains `runs` when `run_eval` spends
  it.

### Integrity fixes

Found by the 0.2.0 build and its stranger-agent test (BACKLOG D-24 to
D-28).

- An entry whose stored file was edited by hand is refused by every command
  that acts on it or registers a successor of it, and by the shipped eval
  scripts, with one line saying to
  restore the file and to use `proofhouse amend`. Before, `gate --replay`
  recorded a verdict against the edited file.
- Eval rows record the hash of the entry they ran on, and `gate` refuses a
  different version of the entry. `report` no longer prints edited prose as
  though it were registered.
- An entry edited and then re-hashed is caught once a fill, an eval or a
  gate has been recorded for it: `verify` reports an error, and `gate`
  (with and without `--replay`), `report`, `fill`, `amend` and `screen`
  refuse it in one line. Before, rewriting `pass_licenses` after an honest
  pass and rebuilding the hash printed the new words under BOUND with
  `verify` OK. An edit-and-rehash made before any fill, eval or gate was
  recorded is still not seen. `run_gate` refuses an entry whose content
  does not match the hash it carries.
- A run that stops after spending its validation block (an exception, or
  an artifact that exits) leaves a `failed` row, counted as a trial, and
  `report` and `verify` show it, for the entry and for its successors. Before, it
  left the block spent and no trace. `CSVAdapter` refuses a file with no
  data rows before anything is spent. The run says so on stderr, and the
  shipped eval scripts print `FAILED:` with the recorded run, not
  `REFUSED:`.
- Each `run_eval` call that spends a validation block counts one run on
  the entry's consumption record, and `verify` warns when the count is
  larger than the ledger rows those runs could have written. A run killed
  outright after spending the block, followed by a normal run, used to
  leave no warning.
- `explore` prints a note for a validation or reserve block it names, and
  for a block name that does not exist; `verify` and `report` name such
  runs when a later validation run uses the block. Nothing is refused.
  Logged with `--kind` other than the default, the note says the row is
  not counted as an exploration trial and not linked to later runs; it
  used to promise the link.
- A second hash, of the data the run reads, is computed by `run_eval` from
  what the adapter returned, so a file that gives the run the same data
  (the same numbers typed differently, columns swapped, an extra column,
  trailing commas, digits past what a float holds) counts as the same data
  when a successor tries to re-measure its line's data, and an adapter
  cannot report a hash of its own over the same data. Any value changed, a
  row dropped or added, dates typed in another format, or an adapter that
  loads a different slice still give a new hash. The adapters'
  `data_values_hash` gives the same value. The text hash is unchanged.
- A successor's `report` shows its line of descent: each ancestor's latest
  verdict and what each amendment changed.

### Python versions

Runs on Python 3.7 and later. The test suite runs on 3.9 to 3.14.
