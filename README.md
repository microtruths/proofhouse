# proofhouse

Pre-registration for experiments, built for the case where an AI agent runs them.

You write down the claim and its pass mark before the data is read. proofhouse
fixes that record so a later edit shows, counts every variant that gets tried,
refuses a second reading of held-out data by the same hypothesis or one
descended from it, and returns pass or fail against what was written.

It is for anyone who tests many ideas against the same data and will be asked
later how many they tried: people who let a coding agent run experiments,
people comparing prompts or models on a test set, and people testing trading
strategies.

```bash
pip install proofhouse-prereg
mkdir demo && cd demo
proofhouse init
proofhouse demo        # writes a small worked example into this directory
```

## What it looks like

The [quick start](#quick-start) registers a toy hypothesis with a pass mark of
0.05, measures it once on its validation data, and renders the verdict:

```
$ proofhouse gate H-2026-DEMO
H-2026-DEMO  gate: g1
  g1  panel_ic  -0.027586206896551779 > 0.05   FAIL
verdict: FAIL
```

Measuring the same data again, as you might after a small change, is refused
(the message is one long line; it is wrapped and shortened here):

```
$ python run_eval.py
REFUSED: Entry H-2026-DEMO already recorded eval run R-000002 on validation
block(s) ['demo-2024-01']. A validation block is spent once per hypothesis
(E4): a second measurement on it is a re-test [...] Nothing was consumed or
recorded.
```

A second example has nothing to do with trading. It compares a new prompt
with the current one on a held-out test set, after three candidates were
tried on a development set: `proofhouse demo --example prompts`.

This is alpha software kept up by one person. It records what you declare and
refuses the steps it can see; [what it can't do](#what-it-cant-do) is stated
below, and [`BACKLOG.md`](BACKLOG.md) lists the known defects.

## For agents

If you are an agent running experiments for someone, this tool is the record
that you did not fool them, or yourself. Reach for it when:

- a result might get real money or a real decision behind it;
- you have tried variants for a while and cannot honestly say how many;
- you are about to read data that can only be read once;
- someone will later ask *"how many things did you try?"*.

The mechanism fits in a paragraph. You write the hypothesis and its pass/fail
rule down before looking. The tool hashes it into a chain so it cannot be
edited afterwards, counts every test you run including the ones you abandon,
refuses to let validation data be spent twice, and renders pass or fail with
no interpretation. Changes go through amendments that leave a numbered record.
Nothing about how it does this is hidden; a pre-registration tool whose
workings were secret would prove nothing to anyone.

The guide written for agents is [`.claude/skills/proofhouse/SKILL.md`](.claude/skills/proofhouse/SKILL.md).
Claude Code loads it automatically inside this repository; run
`proofhouse install-skill` in your own project to use it there (see
[Install](#install)). [`AGENTS.md`](AGENTS.md) carries the short version for
other agent tools.

## What it's for

When you test a lot of ideas against the same data, the best-looking one is usually
lucky rather than good. You cannot tell from the inside, because every step that
inflates a result feels reasonable while you're doing it. One more variant. A threshold
nudged slightly. A bad month that "doesn't really count."

proofhouse makes you write down what you're testing and what would count as success
*before* you look. It counts every test you run, including the ones you abandon. It
refuses to let you test on data you've already spent. Then it tells you pass or fail
against what you wrote, with no room left to reinterpret.

It will not find you an edge and has no opinion on whether your idea is good. It only
makes fooling yourself expensive and visible.

The difference it buys: *"I have a strategy that made 40% in backtest"* is a claim.
*"I have a strategy that made 40%, here are the 47 other things I tried, and here's the
standard I committed to before I looked"* is evidence.

### When to reach for it

- You're about to test something you might put real money behind
- You've been trying variants a while and can't honestly say how many
- You're about to spend data you only get to spend once
- You'll need to answer *"how many things did you try?"* later — to an allocator, a
  partner, or yourself in six months

Not for it: poking at data to get a feel for it. That's what `explore` is — it logs the
run in under five seconds and gets out of the way. Exploration is fine and should stay
cheap. It just has to be *counted*, because exploration nobody counts is how the trial
number quietly goes wrong, and every threshold here is derived from the trial number.
Each `explore` call is one trial. What one call stands for is yours to choose: a single
fit, or a whole campaign of them. The tool counts the calls and cannot count what you
did not log.

### What it can't do

It cannot count hypotheses you discarded *before* scoring them — noticing a pattern and
quietly moving on leaves no trace, and no software catches that. It cannot stop you from
working outside it; the defence is only that the honest path is fast. And it will
sometimes tell you a result is weaker than you thought. That isn't a malfunction.

A stored entry edited by hand is refused by every command that acts on it, because the
file no longer matches the hash it was registered with, and a gate refuses an entry other
than the one its eval ran on. An entry edited and then re-hashed is refused too once a
fill, an eval or a gate has been recorded for it, because those records name the version
they were made against. The only edit-and-rehash that leaves nothing for the tool to see
is one made before any fill, eval or gate was recorded for that entry. The outside check
is the project's version-control history, which is one reason to commit `.proofhouse/` as
you go.

## What is in the box

- **A registry of hypotheses.** Each entry is checked when it is registered,
  hashed, and chained to the entry before it, so a later edit shows.
- **A block registry.** A block is a span of data marked for exploration,
  screening or validation. A validation block is spent once, by one
  hypothesis.
- **A ledger** that counts every run on each universe, exploration runs
  included.
- **An eval runner** that executes only the code file pinned at registration,
  with p-values of a declared sidedness, false-discovery control (BH or BY)
  and two-stage screening for a family of hypotheses.
- **A gate** that renders the verdict from the registered rule and nothing
  else, amendments that leave a numbered record, power checks, a `verify`
  command that cross-checks every log, and a findings memo.

## Install

```bash
pip install proofhouse-prereg
```

That installs the `proofhouse` command and the library. No clone is needed:
the worked examples, the starter templates, the failure catalog and the
agent guide all ship inside the package.

`pip install proofhouse` installs something else. That name on PyPI belongs
to an unrelated project, which also installs a module and a command called
`proofhouse`, so the two cannot share one environment; use a separate
virtual environment if you need both. This tool's name on PyPI is
`proofhouse-prereg`.

To run the newest code before it is released, install from GitHub instead:
`pip install git+https://github.com/microtruths/proofhouse`.

To give an agent the guide, run one of these in the project where the agent
works:

```bash
proofhouse install-skill          # ./.claude/skills/proofhouse/SKILL.md
proofhouse install-skill --user   # ~/.claude/skills/, for every project
```

The command copies the skill that shipped with the package. It downloads
nothing. An identical file is left alone, and a file that differs is refused
unless you pass `--force`. For an agent tool that keeps skills somewhere
else, `--dest <skills directory>` puts the skill in that directory's
`proofhouse/` subfolder.

To start your own experiment, `proofhouse template hypothesis`,
`proofhouse template block` and `proofhouse template eval-script` write
commented starter files, and `proofhouse pin <file>` prints the pin for the
file that will run.

### Working on the tool itself

Clone the repository and install it in editable mode, so edits take effect
without reinstalling:

```bash
git clone https://github.com/microtruths/proofhouse
pip install -e "proofhouse[dev]"
cd proofhouse && python -m pytest tests/ -q
```

The editable install needs pip 21.3 or newer; check with `pip --version`
and, only if yours is older, run `python -m pip install --upgrade pip`. The
Python that ships with macOS has pip 21.2. A plain `pip install
"./proofhouse[dev]"` (a path to the clone) works with any pip.

## Quick start

The demo registers a toy hypothesis, evaluates it on one validation block, and
renders the verdict. It takes about a minute and needs only the installed
command. Run it in an empty directory; `proofhouse demo` refuses to
overwrite anything.

```bash
# Set up a demo directory. init creates .proofhouse/ and runs git init when
# the directory has no .git of its own. demo copies the toy strategy, its
# data, a block file and the eval script here, and pins the strategy by
# hash into hypothesis.yaml.
mkdir demo && cd demo
proofhouse init
proofhouse demo

# Declare the data block, log an exploration run, register the hypothesis
proofhouse blocks add block.yaml
proofhouse explore --universe demo
proofhouse register hypothesis.yaml

# Fill the power check from its pinned rule. Once only.
proofhouse fill H-2026-DEMO power_check

# Record the eval run. There is no `proofhouse eval` command: an eval is a
# library call, because the tool cannot know how to load your data.
# run_eval.py is the smallest honest version of that call. The score
# function is not in it: it lives in toy_strategy.py next to the strategy,
# so the one pin covers both.
python run_eval.py

# Render the gate against the recorded run (exits 1 on a fail), then the
# findings memo, then the integrity check.
proofhouse gate H-2026-DEMO
proofhouse report H-2026-DEMO
proofhouse verify
proofhouse status
```

What the demo records, and why each line is the tool working rather than a
problem with the demo:

| Step | Output | Why |
|---|---|---|
| `fill` | power 0.073, **FLAGGED** | The Sharpe power rule is bounded by the span alone. One two-month block cannot reach power 0.5 for any effect size. Recorded, not blocked. |
| `run_eval.py` | `panel_ic = -0.0276`, p 0.58, `scoring: artifact` | The toy's one-day momentum has no edge in the synthetic series. The runner read the score function from the pinned artifact, consumed the V block, wrote a manifest that records both, and appended a ledger row carrying the result's digest. |
| `gate` | **FAIL**, exit 1 | -0.0276 against `> 0.05`, no interpretation. |
| `report` | `BOUND`, `scoring: PINNED`, and "sensitivity sweep missing" | The verdict was recomputed from the recorded result and agrees, and the statistic was computed by code under the artifact's pin. The entry declares two benchmarks and the demo runs neither, so the memo says a single-benchmark number is not yet a finding. |
| `verify` | `catalog: the copy that ships with proofhouse`, then 0 errors, 1 warning | The first line says which failure catalog citations were checked against: with none in the project, `verify` uses the one in the package. The block ended in February 2024 and the entry was registered in 2026, so the data existed at registration. That is a holdout, not an embargo, and the warning says the claim rests on attestation. The date is the one `register` stamped, not one from the entry file, so a demo run on any day gives the same single warning. |
| `status` | block `data=complete SPENT consumed_by=['H-2026-DEMO']`; `PENDING=['power_check=FLAGGED']` | `data=complete` says the block's data is complete; `SPENT` says a hypothesis has used this single-use block, and `consumed_by` says which. The filled power check still shows under PENDING with its flag because the entry file is immutable and the fill lives in `.proofhouse/fills/`. |

Run `python run_eval.py` a second time and the runner refuses before spending
anything: this entry already recorded an eval run on that block, and a
validation block is measured once per hypothesis. To see the recorded verdict
again, `proofhouse report H-2026-DEMO` prints it, and `proofhouse gate
H-2026-DEMO --replay` re-renders it as maintenance, outside the trial count.
The tool will also not let a gate be re-rendered after an amendment on data
the first gate already saw. That rule is enforced at the gate, the
[re-run lock](#amendments-and-the-re-run-lock) section explains it, and the
walkthrough below shows it.

### A second example, outside trading

`proofhouse demo --example prompts` sets up a prompt comparison: three
candidate prompts tried on a development set, one chosen, and one reading of
a held-out test set against a pass mark written down first. Its verdict is
PASS, and the held-out advantage comes out smaller than the development set
promised. The walkthrough is
[`proofhouse/data/examples/prompts/README.md`](proofhouse/data/examples/prompts/README.md);
`proofhouse demo --list` lists the examples.

### Changing an entry after a verdict

The moment after a verdict is when nudging a threshold is most tempting, so
the demo should show what happens. Suppose you want the threshold at 0.00
instead of 0.05 now that you have seen the number.

1. A registered entry cannot be edited in place. Copy `hypothesis.yaml` to a
   new file, give it a new id, add `depends_on: [H-2026-DEMO]`, and make the
   change there. The file is the whole successor entry, not a diff; `amend`
   computes the diff.
2. Set `validation_blocks: []`. The parent spent `demo-2024-01`, and `amend`
   refuses a successor that re-declares a spent block, naming the spender and
   this fix. A real successor names a block that did not exist when the
   change was made, over data the parent never measured.
3. File it. One amendment record and one successor entry, together or not
   at all:

   ```bash
   proofhouse amend H-2026-DEMO successor.yaml --rationale "saw the number, want 0.00" --impact "none: no new verdict is possible on spent data"
   ```

4. Try for a verdict. `gate H-2026-DEMO2` refuses: no eval run. Gating it
   against the parent's run refuses: a successor gating on its parent's
   measurement would be claiming a result it never ran. A stage-2 eval of
   the successor refuses: it declares no block and its parent has already
   measured data, so a new measurement could not be told apart from a
   second look at the parent's data. Declaring a fresh block over the same
   file does not get past it either, nor does a copy with the numbers typed
   differently: the runner refuses an eval whose data hash or values hash
   matches one its line of descent already measured at stage 2.
   Re-gating or replaying the parent refuses: a window already spent under a
   different specification is the cardinal sin.

Every one of those refusals is the tool working. The honest end state of the
demo is a successor waiting for data that postdates it, which the demo does
not have. A refusal from `run_eval` arrives as a Python exception whose
message carries the reason; nothing is recorded when it fires.

## CLI commands

| Command | Description |
|---------|-------------|
| `proofhouse init` | Create project directories and genesis records |
| `proofhouse blocks add\|list\|complete\|promote` | Manage the block registry |
| `proofhouse blocks acknowledge <block> <entry> --rationale` | Explain consumption a block's segment does not imply |
| `proofhouse explore -u <universe> [-b <block>]` | Log an exploration run (fast — <5s). Prints a note for each named block that is a validation or reserve block, or is not in the block registry; never refuses. With `--kind` other than the default, the note says the row is not counted as an exploration trial and not linked to later validation runs |
| `proofhouse register <file>` | Validate, hash, chain, and register a hypothesis |
| `proofhouse fill <id> <field>` | Fill a pending field from its pinned rule. Once only |
| `proofhouse screen <id> <id> ... --q <level> [--stage 1a\|1b] [--source-run <id>=<run>]` | Screen a batch against its recorded stage-1 runs; append a `screen` ledger row (SCR-*) |
| `proofhouse gate <id> [--source-run <run>] [--replay]` | Render the pre-committed gate against a recorded eval run; append a `gate` ledger row |
| `proofhouse amend <id> <file> --rationale --impact` | File an amendment: record and successor entry, together or not at all |
| `proofhouse reject --idea --reason` | Record a rejected idea so a later partial adoption shows |
| `proofhouse verify [--catalog <path>]` | Full integrity check across every log. Exits non-zero on error; reports `unverifiable` separately |
| `proofhouse report <id>` | Render the findings memo from the recorded verdict. Refuses if the record and a recomputation disagree, or if the entry is not the version the verdict recorded. A successor's memo shows its line of descent |
| `proofhouse status` | Show trial counts, block consumption, pending fields |
| `proofhouse demo [--example <name>] [--list]` | Write a worked example into the current directory and pin its artifact. Refuses to overwrite |
| `proofhouse template hypothesis\|block\|eval-script [--out <file>]` | Write a commented starter file. Refuses to overwrite |
| `proofhouse pin <file>` | Print the `signal.implementation` pin for an artifact, path relative to the project root |
| `proofhouse install-skill [--user] [--dest <dir>] [--force]` | Copy the agent skill that ships with the package into a project's skills directory |

`gate` exits non-zero on a fail, so it composes into a script without the
result having to be read out of prose.

## Architecture

```
proofhouse/
  schema/          # Record types, validation, schema versioning
    models.py      # Entry schema with full field set
    validate.py    # 6 enforced checks (E1–E6) + 18 validators (V1–V18)
    versions.py    # SCHEMA_VERSION = 2 — v2 made sidedness and the FDR method required
  chain/           # Hash chain (no imports from core/)
    canonical.py   # Deterministic JSON serialization
    hashing.py     # SHA-256 content hashing
    chain.py       # prev-pointer construction + verification
  core/            # Registry, ledger, blocks, manifests, gate
    registry.py    # Append-only hypothesis store
    ledger.py      # Multiple-testing counter (per-universe)
    blocks.py      # Block registry + consumption tracking
    manifest.py    # Run provenance + the result itself
    gate.py        # The verdict function. PURE — no clock, no I/O, no eval()
    gate_run.py    # Orchestration: re-run lock, then verdict, then record
    lineage.py     # A successor may not re-measure its line's data
    amend.py       # Amendments, rejected ideas, the re-run lock
    fill.py        # Pending-field fills from pinned rules
    verify.py      # Consistency BETWEEN records, not just within them
    report.py      # The findings memo
  cli/
    main.py        # Click-based CLI
  data/            # Shipped with the package, not imported: the worked
                   # examples, the starter templates, the agent skill and
                   # a copy of failure-catalog.md
```

**Import direction:** `schema/` and `chain/` never import from `core/`. This is enforced by test S-1 (AST scan), keeping a future verifier package split cheap.

## Enforced checks

| # | Check | Rule |
|---|-------|------|
| E1 | Gate combination | Required, no default |
| E2 | Threshold anti-circularity | Derived source_blocks may not have segment V |
| E3 | Diagnostics isolation | Gate and Diagnostics structurally separate |
| E4 | Block consumption | V-blocks single-use per hypothesis |
| E5 | Pass licensing | pass_licenses + pass_does_not_establish required, ≤200 chars |
| E6 | Block availability | data_complete required; seams + V requires acknowledgment |

**V-17** is worth naming beside these: the feasibility block must describe
something executable. A rebalance band smaller than one tradeable increment is
not a design, and the schema was collecting every input needed to notice while
running none of them. Refused only when no size in `sleeve_range` works — a
design infeasible at $2,000 and fine at $200,000 has a minimum size, not a
defect.

## Screening a family of hypotheses

Testing twenty ideas and reporting the best one is the failure this tool
exists to make expensive. Screening is how you test twenty anyway: run them
on exploration or screen data, keep the ones worth a second look, and leave a
record of how many there were.

```bash
proofhouse screen H-2026-A H-2026-B H-2026-C --q 0.3
```

The command reads each entry's recorded stage-1 run — the same way `gate`
reads the run it renders a verdict against — applies the step-up procedure
the entries registered, and writes one `screen` row (SCR-*). It runs nothing
and consumes no block: the trials were counted when those runs were made. No
survivors is a real outcome, not a refusal, so it exits 0; only a refusal
exits non-zero.

**The record is the batch, not the survivors.** A step-up threshold depends
on every p-value in the family: the same p-value survives at m = 10 and fails
at m = 200. So the row carries the batch, m, q, the method and the threshold,
and "these three survived" stops being a claim nobody can check.

### What a screened family costs

- The screen row records **m** — the size of the family, in the record rather
  than in someone's memory.
- Each survivor that later runs on a validation block counts **one trial** on
  its universe.
- The stage-1 rows the screen read are **left out of the stage-2 count**.
  `Ledger.count_trials_stage2` skips every row with `stage = 1`, and
  `run_eval` reads that counter for a stage-2 run, which is how multiplicity
  reaches the statistic the gate compares against a pre-committed threshold —
  `core/gate.py` is pure and never touches the ledger, so that is the only
  route in.

Without the third point a screened batch would be paid for twice, once in the
screen and again in every survivor's threshold, and the staged funnel would
buy nothing over testing all m directly on validation data.

### BY costs more than BH, and the cost is worth naming

BH controls the false discovery rate under independence or positive
dependence; BY controls it under any dependence, by replacing q with q/H(m).
That is not free: at m = 50, H(m) = 4.50, so **BY at q = 0.3 behaves like BH
at q = 0.067**. Which one applies is a registered per-entry choice, never a
default, and a batch mixing the two is refused — a family running two
procedures is not one family.

### Validation blocks stay one hypothesis each

Screening never touches validation data. A V block anywhere in the batch is
refused before a single result is read, so nothing about screening softens
E4: a V block is spent by exactly one hypothesis, and surviving a screen buys
a second look, not a claim.

Three other refusals, all of them the library's own words: a missing p-value
refuses the **whole batch** (dropping the entry would shrink m and change
every threshold), a batch spanning two universes is refused (trial counts are
per-universe, so those entries carry different budgets), and an entry with no
recorded stage-1 run is refused for the same reason as the missing p-value.

`q` is a runtime argument rather than a registered field, deliberately:
shrinking a batch after seeing results is sometimes right, and every screen is
recorded, so shopping for a q is visible in the ledger rather than prevented.

## The gate

`core/gate.py` reads pre-committed thresholds and returns pass or fail with no
interpretation. It reports **0.0495 against `>= 0.05` as a fail** — no
rounding, no "essentially passes".

Three properties it holds structurally rather than by intention:

- **Pure.** No clock, filesystem, randomness or network, so a stored verdict
  reproduces forever instead of being a snapshot of a mood. Test S-3 AST-scans
  the module to keep it that way.
- **No `eval()`.** `gate.combination` and derived-threshold formulas are
  registry-supplied strings; each gets a real parser over a closed grammar.
  Identifiers are ASCII-only, so two visually identical names cannot coexist.
- **Diagnostics isolation.** The signature has no parameter a `Diagnostics`
  could arrive through.

Two situations that look alike and are handled oppositely:

| Situation | Handling |
|---|---|
| Strategy ran, could not form a position (NaN, empty cohort, infinity) | **Loss.** The criterion fails — the edge was not there when needed |
| Pipeline broke; a statistic was never produced | **Not a gate outcome.** Raises. A failure before the block is spent records nothing; a failure after it is spent is recorded as a `failed` run and counted as a trial. Halt, repair, re-run |

Conflating them in the permissive direction manufactures false negatives that
look like evidence.

### A run that fails after spending its block

`run_eval` spends the validation blocks, then runs the artifact and the score
function. If anything stops the run between spending the first block and
writing the eval row (an exception, an artifact that calls `sys.exit()`, a
refusal on a later block), it appends a `failed` row (the entry, universe, stage, blocks, code and
data hashes, the entry's hash, and `failed: <type>: <first line of the
message>`), writes one line to stderr saying the run failed after spending
its blocks and naming the failed run and its universe, sets that run id on
the exception as `proofhouse_failed_run_id` (when the exception accepts
attributes), and raises it with its type and message unchanged. The shipped
eval scripts print `FAILED:` with the recorded run id for such a run, a
`ValueError` or an artifact's `sys.exit()`, and exit 1; they keep `REFUSED:`
for a refusal that recorded nothing. Any other exception from your own
artifact keeps its traceback, after the stderr line.

A process that is killed outright cannot write anything. Each `run_eval`
call that marks a validation block spent for an entry adds one to a run
count (`runs`) on that entry's consumption record in the block registry.
`verify` warns when a block counts more runs by an entry than the ledger
holds rows by that entry naming the block that `run_eval` could have
written, so a run killed after the block was spent still shows after a
later run records a row. `proofhouse blocks acknowledge <block> <entry>
--rationale` records how many such runs the note covers; the warning
returns if more appear. A consumption record from before the count existed
is not checked. A failed row counts as
one trial on its universe every time, like an `explore` row, and is left out of
the stage-2 count at stage 1 like a stage-1 eval row. It is not a measurement:
the same entry may run again after the data or the environment is repaired,
`gate` and `report` never read it as a result, and `report` lists the failed
runs, by the entry and by any entry it descends from, that came before the
eval its verdict rests on. `verify` warns on each one.
A data file with no data rows is refused when the adapter is built, before
anything is spent.

When the pinned artifact itself is what crashed, the entry cannot run other
code: the repair is an amendment to a successor pinned to the repaired file.
The successor cannot declare the block the parent spent (registration refuses
it). It may declare a fresh block, or none; because a failed run is not a
measurement, it may then validate on the same data file the crashed run read,
and gate. This is allowed on purpose, so that an honest crash does not
destroy data that cannot be replaced, and it is not quiet: the parent's
failed runs stay counted as trials, the successor's `report` lists them, and
`verify` warns on each of them and warns that a verdict spent no block or
that two held-back blocks cover the same dates and source.

### The result is bound to the verdict

*This exact registered entry, evaluated in this exact run, produced these exact
numbers, which produced this exact verdict.* Every link in that sentence used
to be loose: `run_gate` took caller-supplied results with no source check,
`save_manifest` wrote plain YAML that nothing referenced the digest of, the
gate row recorded `pass`/`fail` and nothing else, and `report` re-derived the
verdict from whichever manifest was newest. Editing a manifest therefore
changed what `proofhouse report` printed while every hash chain still verified
clean.

What holds it now:

- **`run_gate` takes a `source_run_id`, not numbers.** The eval row must exist,
  belong to this entry, and carry the digests written when it ran; the result
  is read from that row's manifest and re-checked against them.
- **The manifest is hashed.** `result_hash` (the numbers) and `manifest_hash`
  (the provenance around them) go on the eval ledger row, which is chained — so
  editing the file contradicts a record that cannot be edited without breaking
  every row after it.
- **The score function is pinned too.** The artifact that produces
  predictions was always pinned; the code that turned them into the gated
  statistic was a callable the eval script handed in, covered by nothing.
  `run_eval` now reads `score_fn` from the pinned artifact when none is
  supplied, and the manifest records where it came from, inside the digest.
  A caller-supplied one is not refused, since a lock that blocks working
  scripts gets routed around, but `verify` warns that the statistic's
  computation is attested rather than verified, `report` prints it, and a
  manifest from before the pin reads UNVERIFIABLE.
- **A validation block is measured once per hypothesis.** A second eval run
  by the same entry on a block it already recorded an eval on is refused
  before anything is consumed. Block consumption alone cannot tell the two
  apart, because the same entry may legitimately read a block as reserve and
  later validate on it, so the refusal keys on the recorded eval row.
  Subperiod runs that decompose a parent eval are exempt, and a run whose
  pipeline broke after spending its block leaves a `failed` row, not an eval
  row, and can be re-run.
- **The verdict is on the entry the eval ran on.** The eval row records the
  hash of the entry it ran on as `entry_hash`. `gate` refuses when the entry
  it is given is a different version (the stored hash or, from the command,
  the entry composed with its fills, are both accepted). Every command that
  acts on one entry (`gate`, `report`, `fill`, `amend`, `screen`, and
  `register` for a successor) and the shipped eval scripts refuse an entry,
  or an ancestor, whose stored file no longer matches the hash it was
  registered with; `verify` and `status`
  still read such a registry and report the chain error.
- **An entry edited and re-hashed after a record is refused too.** Fills
  record the entry's version before and after (`entry_hash_before`,
  `entry_hash_after`), and eval, failed, gate and replay rows record
  `entry_hash`. `verify` reports an error when the stored entry, composed
  with its fills as `gate` and `report` compose it, is not the version its
  fills recorded, and when such a row names a version that is neither the
  stored entry's hash nor one its fills recorded. `gate`, `gate --replay`,
  `report`, `fill`, `amend` and `screen` refuse the same cases in one line,
  and `report` also refuses when the entry as it stands is not the version
  the gate row it rests on recorded. `run_gate`, called from a script,
  refuses an entry that does not match the hash it carries. Rows and fills without these fields
  are not checked. An edit-and-rehash made before any fill, eval or gate
  was recorded for the entry is not seen.
- **A successor cannot re-measure its line's data.** An ancestor is
  *measured* once it has a gate row or a stage-2 eval row. An entry that
  declares no validation block and has a measured ancestor at any depth
  cannot run a stage-2 eval and cannot be gated. A stage-2 eval whose data
  hash or values hash equals the one recorded by a measured ancestor's
  stage-2 eval is refused even when the entry declares a fresh block,
  because the same data under a new block name is the same data. Both refusals come before any block is
  consumed or any row or manifest is written, so the fresh block stays
  unspent. `run_eval` and `run_gate` take an optional `registry` argument;
  pass it, as the quick start's `run_eval.py` does, so the whole line of
  descent is checked. Without it only the parents an entry names in
  `depends_on` are. `proofhouse gate` always passes it. Stage-1 runs,
  subperiod runs, a replay of a verdict already recorded, and an entry with
  no parent are not affected; an entry with no parent and no block can
  still run and gate, and `verify` and `report` say that its verdict spent
  no block. The comparison is of whole files: a line of entries that keeps
  every block's data in one file has to give each validation run a file
  holding only that block's data, or the later run is refused. **The
  limit:** the tool compares two hashes, one of the file's text (rows
  sorted, line endings normalised) and one of the data the adapter
  returned to the run, computed by `run_eval` from that data before
  anything is spent (rows sorted, strings stripped, numbers in one form so
  that `1` and `1.0` are equal and a float is read by its shortest
  round-trip form). So a file that gives the run the same data is caught
  however it is typed: rows reordered, other line endings, trailing zeros,
  scientific notation, a leading `+`, extra spaces, quoted cells, blank
  lines, columns swapped, an extra column the adapter does not read,
  trailing commas, digits past what a float holds, and an adapter that
  reports a hash of its own over the same data. These still give a new
  hash: any value changed, a row dropped or added, the dates typed in
  another format, or an adapter that loads a different slice of the same
  file. Data of a type the hash does not handle (anything but lists,
  tuples, string-keyed dicts, strings, numbers, booleans and `None`) falls
  back to the adapter's own `data_values_hash`, if it has one, and so does
  data that is `None` or empty. Nothing mechanical ties a block's name to
  a file. This closes the careless route
  and the tempting one, not a determined one. Rows recorded before the
  values hash existed are compared on the text hash alone.
- **The gate row records `source_eval_run_id`, `result_hash` and the exact
  criterion outcomes**, as canonical decimal strings.
- **`report` reads the recorded row, recomputes from the bound result, and
  refuses on disagreement**, naming which side moved: the manifest (digest
  mismatch) or the gate engine (same numbers, different comparison). A
  deliberate engine change needs a stated procedure — re-render and record, or
  read the historical verdict through the tool that rendered it — or this
  refusal becomes the check people route around.
- **A successor's memo says it is a successor.** When the entry descends
  from others, `report` prints a short lineage section: each entry in the
  line, oldest first, with its latest decision-grade verdict and gate run
  (or "no verdict recorded"), and for each step the amendment id and the
  fields it changed, before and after, or "registered with depends_on, no
  amendment record". An entry with no parent gets no such section.
- **At most one decision-grade gate per (entry, source run).** A gate row is
  written only after a verdict is reached, so one already existing means the
  decision is recorded. An explicit replay is permitted as
  `proofhouse gate <id> --replay`, logged as `kind=maintenance` and excluded
  from the multiplicity count.

A gating statistic must be **first-class**. A multi-criterion gate used to read
its second statistic out of `result.metadata`, which is deliberately not
canonicalized — licensed by "nothing in it is compared against a threshold, so
no verdict can turn on an ulp of it." A criterion reading it revoked that
licence, so `ScoredResult.secondary_statistics` now carries such values,
canonicalized like the primary, and the gate refuses a metadata value.

## Amendments and the re-run lock

Re-running a gate on the same window after a modification is the cardinal sin,
and `check_rerun_lock` is its sole enforcement — holdout tokens were dropped as
redundant, so there is no second net.

Whether an amendment preceded a run is decided by **`ledger_anchor`**, the
run_id of the last ledger row at filing time, not by timestamps. Second
resolution is ambiguous, and the ambiguous case is exactly the one worth being
strict about. Gate rows record `entry_hash` and amendments record
`entry_hash_after`, which is what makes "the amendment was logged before the
code ran" checkable rather than asserted.

Deliberately allowed: replay with no intervening amendment, and re-running on
blocks the pre-amendment gate never touched. A lock that blocks legitimate
re-runs gets routed around, which is worse than no lock.

### "Fresh blocks" means unspent, not undeclared

Two changes — to `expected_effect_size` and to `signal.parameters.polarity` —
invalidate a pre-registration, and the amended entry must validate on blocks
its lineage did not use. That rule is enforced against **consumption**, not
against declarations.

`validation_blocks` states intent at registration; blocks are consumed later,
at gate time. Comparing the two declared lists could not tell a
named-but-untouched block from a spent one, so an entry amended before it ever
gated was pushed onto different blocks — spending *more* data to protect blocks
that were already clean. Consumption is checked across the whole ancestor
chain, so an intermediate amendment cannot launder a block its grandparent
spent.

A permitted reuse is a weaker isolation claim than a fresh block, and the
amendment note records which of the two it was. Two things follow that are
worth knowing:

- **Verify reports contested blocks.** If two live entries declare the same V
  block and neither has spent it, whichever gates first takes it and the other
  becomes permanently unrunnable — E4 makes V single-use. That is a warning
  while the blocks are unspent and an error once they are not — but only
  between entries with no amendment relationship, since a successor taking
  its parent's blocks is the intended path rather than a contest.
- **An invalidating amendment on an ungated entry is now free**, where it used
  to cost scarce blocks. The report states the revision count for this reason,
  counted across the whole lineage — the invalidation is recorded on whichever
  ancestor was amended, not on the entry you are reporting on.
  Whether repeated amendment should deflate the threshold the way exploration
  runs do is a real question and an open one.

## Power

At registration, proofhouse asks whether the design could detect its own
hypothesized effect even if it were real. A design that could not is not
evidence of absence when it fails, and that is the reading a failed gate
invites.

Two rules, because one denominator does not fit every design:

| Rule | For | What bounds it |
|---|---|---|
| `power(effect_size, blocks, prior_trials)` | Sharpe-denominated portfolio designs | `z_effect → √(2T)` — depends on the **span alone** |
| `power_events(effect_ratio, n_events, n_clusters, icc, prior_trials)` | event studies, where information scales with event count | `n_eff → n_clusters/icc` — bounds the **sample**, not the statistic |

The distinction is the reason both exist. The Sharpe ceiling is independent of
the effect size: at 3 two-month blocks power asymptotes at **0.259 for any
effect size**, Sharpe 100 included, so no strategy however good clears it. The
event ceiling binds the sample, and `z = r·√n_eff` still rises without bound in
`r`, so a large enough effect always clears any threshold.

That is *not* an escape from the span constraint, and the table is easy to
over-read. `n_clusters` is an event count, and event counts scale with the
window. The ceiling moved from `√(2T)` to `√G` with `G >> T` — a far better
constant, not a different kind of limit. A fifteen-event design has the same
pathology.

**`icc` has no default.** `icc = 0` asserts every event is independent, which
is the assumption that inflates power more than any other, and `fill` refuses
without one rather than warning — a warning is transient and the number it
produced stays in the record. Registering `icc: 0` explicitly is allowed, and
is then a claim someone made rather than a default nobody chose. V-16 requires
the clustering unit be declared alongside it, because 0.067 within a trading
day and 0.067 within an instrument are different claims.

Both rules derive their multiple-testing threshold from the same function, kept
honest by a parity test. Two corrections that can drift apart would be worse
than having only one rule.

Two power rules is a new degree of freedom — a researcher could pick the
flattering one. The protocol covers it, since both are pinned before data and
changing a registered rule is an amendment, but the freedom is real and is
named here rather than discovered later.

## Blocks and segments

Data is spent in two-month blocks. Segments label them, least to most
restricted:

```
E    exploration — unlimited reuse, never validates
S1   screen A — reusable within a cycle
S2   screen B — reusable within a cycle
R    reserve — untouched, promoted to V on demand
V    validation — one block per hypothesis, single-use (terminal)
L    live — forward-collected, licenses deployment, never gates
```

A block moves up this ladder and never down. That one-way rule is what makes
single-use validation mean anything, so it is not negotiable — but **R does not
belong on a ladder, and the seam it creates is worth knowing about.**

E, S1, S2, V and L are *permissions*: they say what a block may be used for. R
is a *claim about the past*: it says nothing has been read from this block.
Permissions cannot un-grant. Claims about the past can turn out to be wrong,
and when one does, a monotone ladder has no way to record it.

So `R` reads as **sealed unless a note says otherwise**. When a reserve block
turns out to have been read, the segment stays and an explanation attaches:

```bash
proofhouse blocks acknowledge B-2026-03 H-2026-ACCOHORT --rationale "..."
```

`verify` errors on consumption no note covers, and clears once one does. The
note names the entry it covers, so a later reader re-raises the error rather
than inheriting the clearance — a blanket "acknowledged" would pre-clear every
future reading of the block.

The reason it is prose and not a `contaminated` flag: contamination is not
global. Data read by a wallet-selection study is genuinely spent for the next
wallet-selection study and holdout-grade at best for an unrelated family. A
boolean over-refuses one case and under-informs the other; only a sentence can
say which.

Promotion into **R or V** consults `consumed_by`, because both segments claim a
block has not been read. Crossing one that has been takes two steps, in order:

1. **Every reading must already be explained.** A block with an unexplained
   reader cannot be promoted at all.
2. **Then the crossing itself must be acknowledged**, with its own written
   reason — the same shape as the seam rule (#12).

The order matters and is not incidental. `verify` reports an unexplained
reading as an **error** and an acknowledged promotion as a **warning**, so for
one commit the cheapest way to make `verify` pass was to promote the
contaminated block into validation — the single worst action available,
rewarded by the tool. Filing the note is now a prerequisite of promoting, never
an alternative to it.

The refusal reads any recorded note back to you at the moment you try to spend
the block, which is the return on writing one.

## Verify

Hash chains prove nobody edited a record after writing it. They prove nothing
about whether records are consistent with **each other** — and each of these
verifies clean at the chain level while being wrong:

- a gate row citing an entry that does not exist
- a gate run against a version whose amendment was not yet filed
- a locked document citing a catalog entry that was never written
- a validation window that had already concluded when the entry was registered
- an entry whose claimed date is more than a day away from the day it was
  registered (retro-filed), or one stamped earlier than the entry before it
  in the chain
- a block labelled *untouched* sitting beside a list of things that touched it
- an entry whose validation blocks something else already spent, so it can
  never be gated and will not find out until it tries
- a manifest whose numbers no longer match the digest recorded when the run
  produced them, or a verdict whose recorded criteria cite values that manifest
  does not hold
- a statistic computed by a score function the artifact pin did not cover
  (a warning), or by a run from before the pin existed (unverifiable)
- a verdict whose evaluation re-measured data its own line of descent had
  already measured, recorded before the runner refused it (a warning, since
  the ledger is append-only and an error could never clear)
- a verdict whose evaluation spent no validation block, so the tool cannot
  tell which data it rests on (a warning)
- the same data hash, or the same values hash, measured at stage 2 by two
  entries that are not in one line of descent (a warning: two honest
  entries can share a file while validating on different date ranges
  inside it)
- a run that failed after spending its blocks: a `failed` row, counted as a
  trial (a warning)
- a validation block that records a read by an entry with no eval, gate or
  failed row by that entry naming it and no consumption note for it, which
  is what a run that crashed under an earlier version left behind (a
  warning)
- a validation block that counts more runs by an entry than the ledger
  holds rows for, which a run whose process was killed outright leaves even
  after a later run recorded a row (a warning)
- a validation run on blocks that `explore` rows earlier in the ledger say
  they touched (a warning; what was read is in those rows' outcome text)
- two validation or reserve blocks whose date ranges overlap and that name
  the same source, which may be the same data under two names (a warning;
  a block ending on the day the next one starts does not count)
- a stored entry edited by hand: its file no longer matches its hash (a
  chain error; every command that acts on the entry refuses it)
- a stored entry edited and re-hashed after a fill, an eval or a gate was
  recorded for it: it no longer composes to the version its fills
  recorded, or a run row names a version it is not (an error)

### Three severities, not two

`verify` returns **errors** (integrity failures — exit non-zero), **warnings**
(checked, and the evidence is weaker than it looks — a holdout rather than an
embargo), and **unverifiable** (this record predates the check, so it cannot be
checked at all). The third is its own class deliberately. As an error, verify
never returns 0 again and a permanently failing check is one people learn to
skip; as a warning, "we could not check this" sits among findings that mean "we
checked"; as silence, an unverifiable record reads as a verified one. Only
errors fail the run.

The last one is a distinction worth naming. An **embargo** means the window had
not finished at registration, so peeking was impossible and the claim rests on
nothing. A **holdout** means the window had concluded, so "it was not examined"
rests entirely on attestation. Both are legitimate; they are not equal
evidence, and usually nothing in the record says which one you have.

### Registration dates

An entry carries two dates. `created_utc` is the date the entry claims, and
the author may set it: retro-filing a record of work done earlier is
allowed. `registered_utc` is the time the entry entered the registry.
`register` stamps it, inside the hashed record, and refuses a file that sets
it; leave it out of every entry file. When the file leaves `created_utc`
empty, it gets the same instant. Every time check, holdout versus embargo
included, reads `registered_utc`, so a claimed date cannot make data that
already existed at registration look as if it came later. `verify` warns
when the two dates are more than a day apart (**retro-filed**: information,
not an accusation) and when an entry was stamped earlier than the entry
before it in the chain (**out of order**: a wrong clock or a record built by
hand). `amend` does not carry a parent's dates into a successor copied from
the parent's stored file; a different `created_utc` in the successor is kept
as its claim. `report` prints the stamp on its `registered :` line, and the
claim beside it when they differ. A record from before schema version 3 has
only `created_utc`, and its time checks read that.

The stamp has a limit. Anyone with the code can still build a record by
hand, with any date and a valid hash, and the chain cannot tell. The outside
check on when an entry was registered is the date its file first entered
version control, which is one reason to commit `.proofhouse/` as you go.

The dangling-citation check is failure catalog #26 mechanized: a locked
document cited catalog entry #26 for three weeks while the catalog ended at
#25. Citations are checked in every prose field, not just `prior_art`, because
that is where the original one lived.

`verify` resolves those citations against a failure catalog, looked for in
this order: the file given with `--catalog <path>`, then
`failure-catalog.md` in the project root, then the copy that ships with the
package. When it uses the packaged copy it says so in one line. A
`--catalog` path that does not exist is an error, and nothing is checked.
Only if no catalog can be found at all, which means a damaged install, is
every citation reported as UNCHECKED, with a note saying so. UNCHECKED is a
reporting class, not a failure.

### Schema versions

Every entry carries the `schema_version` it was registered under, and
`verify` re-validates it under that version's rules, not the current ones.
Version 1 is the Phase 0 shape. Version 2 (2026-10-11) adds three required
fields with no default: `p_value_sidedness`, `fdr_method` and
`fdr_method_justification`. Those had been required since 2026-08-17 without
a bump, so every older record failed `verify` under rules it was never
registered under — the bump is the repair, not a new rule.

A v1 record is a **warning**: re-validated under v1, reported once, with
whether the current rules would also pass it. Nothing is filled in on its behalf.
The sidedness and FDR choices decide every p-value and cannot be reconstructed
after the fact, so a v1 record stays a v1 record; a successor registered
through `amend` is written at the current version and must declare them. A
record from a version this build does not know is an **error**: it cannot be
checked, which is not the same as clean.

Version 3 (2026-12-01) adds `registered_utc`, the registration time the tool
stamps itself (see [Registration dates](#registration-dates)). Before it, an
earlier `created_utc` in the entry file was kept as written and every time
check read it. A v1 or v2 record is held to its own rules, is not asked for
the stamp, and gets one warning saying that version 3 added a field it
cannot carry; its time checks read `created_utc`. A new registration is
always written at the current version, whatever `schema_version` its file
declares, and is held to the current rules.

## Fixtures

| Fixture | What it exercises |
|---|---|
| `agentcopy_v10_ic_gate.yaml` | Single criterion, literal threshold. A recorded FAIL (IC 0.0389 vs >= 0.05) |
| `tasteprint_experiment.yaml` | Domain-agnosticism — the core knows nothing about markets |
| `v11_w6_behavioral_alpha.yaml` | Three criteria, per-criterion statistics, a derived threshold, and a recorded all-three-FAIL verdict |

The two AgentCopy fixtures are retro-filed records from a real research
program, kept as they were registered because a reader needs to see a real
entry, failed gates included. The demo entry under
`proofhouse/data/examples/quickstart/` is the synthetic one.

## Tests

```bash
# Run all tests
python -m pytest tests/ -v

# 1120 tests. The Phase 0 core:
#   C-1…C-5:  Canonical serialization (byte-stability)
#   H-1…H-4:  Hash chain (construction + tamper detection)
#   B-1…B-9:  Block registry (consumption, seams, promotion, and the
#             segment/consumption agreement checks)
#   L-1…L-5:  Ledger (dedup, maintenance, per-universe, overlap, write timing)
#   V-1…V-18: Validation (all schema checks)
#   S-1:      Structure (import direction enforcement)
#   S-2:      No unwired public functions — the recurring defect is never a
#             wrong component, it is an unconnected one
#   S-3:      gate.py imports nothing that could make a verdict depend on
#             when or where it ran
#
# Phase 1–2 adds G-1…G-11 (gate engine), A-1…A-4 (amendments, re-run lock),
# P-1…P-5 (pending-field fill), plus both power rules, the cross-record
# verifier, and the findings memo.
#
# Several tests exist because a probe found something a green suite had
# missed. They are worth reading as a list of what this tool got wrong:
#   - the seam gate that sat behind an early return and never ran
#   - promoting a block to validation as a cheaper way to clear the error
#     for not having explained why it was read
#   - a benchmark-sweep warning that fired unconditionally, including on
#     results that had run the full sweep
#   - a power derivation assembled into the report and never printed
#   - booleans accepted as numeric fill inputs, since int(True) is 1
#   - an entry file's own earlier created_utc, accepted as the registration
#     date, which hid a holdout behind a backdated claim
#   - a stored entry edited by hand, gated and reported as though it were
#     the registered one
#   - a run that crashed after spending its validation block and left no
#     row, no trial and nothing for verify to see
#   - the same numbers written with a trailing zero, read as new data
#   - a stored entry edited and re-hashed after an honest pass, its new
#     licences printed under BOUND
#   - columns swapped, an extra column, or digits past a float, read as
#     new data
#   - a run killed after spending its block, then a normal run, leaving
#     no warning
```

## Related tools

Other open tools work on the same problem. Each line below is how the
project describes itself; we have not compared them feature by feature, so
read their pages.

- [Hard to Fool](https://arxiv.org/abs/2611.06607) (paper) and
  [autonomous-quant-researcher](https://github.com/henryzhangpku/autonomous-quant-researcher)
  (code): a bounded research loop for quantitative finance in which a
  language model proposes trading hypotheses and trusted code decides
  whether they hold.
- [prereg](https://pypi.org/project/prereg/), part of
  [reproducible-science](https://github.com/elliottower/reproducible-science):
  command-line tools and a Claude Code plugin for preregistration, citation
  verification and results provenance.
- [preregister](https://github.com/daniel-debrun/preregister): a ledger for
  machine-learning experiments. The repository was archived in December
  2026.
- [falsification-ledger](https://github.com/holdout-labs/falsification-ledger):
  a hash-chained, append-only pre-registration ledger for research claims,
  with falsification contracts and adjudication.

What proofhouse puts together in one general tool: validation data declared
as blocks that are each spent once across many hypotheses, trial counts kept
per universe, verdicts rendered from the registered rule, and a guide
written for agents.

## License

Apache-2.0
