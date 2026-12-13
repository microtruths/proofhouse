# Changelog

## 0.2.0

The first numbered release. The record format is unchanged (schema version
3), and a registry written by 0.1.0 verifies the same under 0.2.0, with one
difference noted under `verify` below.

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
- `report` says so when the stored entry was edited after its gate.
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

### Python versions

Runs on Python 3.7 and later. The test suite runs on 3.9 to 3.14.
