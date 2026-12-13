# Example: does prompt B beat prompt A on a held-out test set?

This example has nothing to do with trading. It is the kind of experiment
an AI agent runs all the time: try a few new prompts, pick the one that
looks best, and claim it is better than the current prompt.

The trap is in "pick the one that looks best". If you try three prompts on
the same development set and keep the winner, the winner's score is partly
luck. The honest check is a test set nobody has looked at, read once, for
the one prompt you chose, against a pass mark you wrote down first.

proofhouse keeps the record of that check. In this example it:

- counts the three prompts you tried, so the result carries "3 tried";
- fixes the claim, the statistic and the pass mark before the test set is
  read, and pins the code that computes the statistic by hash;
- reads the held-out test set once, and refuses a second measurement of it.

It cannot stop you from reading the test file with another program, or
from not logging a prompt you tried. It records what you declared and
refuses the steps it can see.

The data is synthetic. `make_data.py` generates it from a fixed seed, and
was set up to make the lesson easy to see; its docstring says how.

## The files

| File | What it is |
|---|---|
| `example.yaml` | What `proofhouse demo --example prompts` reads: the files to copy, the template, the artifact to pin, the next commands. Not copied |
| `make_data.py` | Writes both CSV files from a fixed seed, into the folder it sits in. `python make_data.py --check` confirms the files match |
| `dev_scores.csv` | Development set: 200 items, scores for prompt A and candidates B1, B2, B3 |
| `test_scores.csv` | Held-out test set: 200 different items, scores for A and the chosen prompt only (`score_a`, `score_b`) |
| `dev_block.yaml` | The development set as an exploration block (segment `E`: read as often as you like, never validates) |
| `test_block.yaml` | The held-out set as a validation block (segment `V`: spent once, by one entry) |
| `explore_dev.py` | Prints each candidate's development-set comparison with A |
| `prompt_compare.py` | The pinned artifact: the comparison and its score function (paired t on B minus A) |
| `hypothesis.template.yaml` | The entry, with two placeholders for the pin. Its comments explain each field. Written into your directory as `hypothesis.yaml` with the pin filled in |
| `run_eval.py` | The one measurement on the held-out set, through `PairedScoresAdapter` |

## Walkthrough

Run it from an empty directory. `proofhouse demo --example prompts` copies
the files into the current directory, pins the artifact into
`hypothesis.yaml`, and refuses to overwrite anything. No clone is needed.

```bash
mkdir prompt-demo && cd prompt-demo
proofhouse init
proofhouse demo --example prompts

# Declare the two data sets and what each may be used for.
proofhouse blocks add dev_block.yaml
proofhouse blocks add test_block.yaml

# Explore: compare each candidate with A on the development set.
python explore_dev.py
```

```
Development set: each candidate minus prompt A, per item
  candidate  items  mean difference  paired t
  B1           200          +0.0167      1.71
  B2           200          +0.0450      4.62
  B3           200          +0.0170      1.73
Each line above is one trial. Log each with proofhouse explore.
```

B2 looks clearly best. Log every candidate you looked at, not only the
winner. Each `explore` call is one trial on the `prompts` universe; the
note and the block name say what was tried and on which data.

```bash
proofhouse explore --universe prompts --blocks-touched prompts-dev-2026-10 --outcome "B1 vs A on dev: mean +0.0167, t 1.71"
proofhouse explore --universe prompts --blocks-touched prompts-dev-2026-10 --outcome "B2 vs A on dev: mean +0.0450, t 4.62"
proofhouse explore --universe prompts --blocks-touched prompts-dev-2026-10 --outcome "B3 vs A on dev: mean +0.0170, t 1.73"
```

```
Logged explore run on universe 'prompts'. Trial count: 1
Logged explore run on universe 'prompts'. Trial count: 2
Logged explore run on universe 'prompts'. Trial count: 3
```

Now write the claim down, before the held-out set is read. `hypothesis.yaml`
says: B2 beats A on the held-out items, measured by a paired t statistic,
pass if t > 2.0. Register it, then fill its power check once from the
rule it registered.

```bash
proofhouse register hypothesis.yaml
proofhouse fill H-2026-PROMPT power_check
```

```
Registered: H-2026-PROMPT
  ...
H-2026-PROMPT  power_check filled
  rule  : power_events(effect_ratio, n_events, n_clusters, icc, prior_trials)
  value : 0.57807753589448674
  ...
```

Power 0.58: if B2's true advantage is the registered effect size (0.2
standard deviations), 200 items clear the bar a little more often than
not. The power rule raises the bar for the three trials, to about 2.6
standard errors, so it is stricter than the gate's own t > 2.0. The figure
is recorded, not used to block anything.

Read the held-out set, once:

```bash
python run_eval.py
```

```
H-2026-PROMPT  eval run recorded as R-000004
  items       : 200
  mean B - A  : +0.0276
  statistic   : paired_t = 2.6587
  p_value     : 0.0042 (one-sided)
  trial_count : 3 (read from the ledger by the runner)
  scoring     : artifact (covered by the artifact pin)
  blocks spent: ['prompts-test-2026-11']
  manifest    : .proofhouse/manifests/R-000004.yaml
Next: proofhouse gate H-2026-PROMPT
```

The held-out advantage is +0.028, not the +0.045 the development set
showed. That drop is the lesson: B2 won a three-way contest on the
development set partly by luck. (In this synthetic data the true advantage
is +0.025, and B1 and B3 are truly almost as good.)

Render the verdict against the pass mark written down earlier:

```bash
proofhouse gate H-2026-PROMPT
```

```
H-2026-PROMPT  gate: g1
  g1  paired_t  2.6586625422576819 > 2   PASS
verdict: PASS
licenses: Saying that B2 scored higher than A on these 200 held-out items, by a margin the registered gate accepts.
does not establish: That B2 is better on other tasks, other models or real users, or that the size of the gap on the development set is real.

recorded as R-000005 (source eval run R-000004)
```

Now try to measure the held-out set again, as you might after a tweak:

```bash
python run_eval.py
```

```
REFUSED: Entry H-2026-PROMPT already recorded eval run R-000004 on validation block(s) ['prompts-test-2026-11']. A validation block is spent once per hypothesis (E4): a second measurement on it is a re-test, and a gate on that measurement would be a second verdict on data already judged. Nothing was consumed or recorded. To re-render the recorded verdict: proofhouse gate H-2026-PROMPT --replay. To change the specification: file an amendment and validate on a block that postdates it.
```

Finally, check the whole record:

```bash
proofhouse verify
```

```
catalog: the copy that ships with proofhouse, at .../site-packages/proofhouse/data/failure-catalog.md
  WARNING [temporal] H-2026-PROMPT: validation block prompts-test-2026-11 ended 2026-11-30 but the entry was registered 2026-12-12. This is a HOLDOUT, not a temporal embargo: the data existed at registration, so 'it was not examined' rests on attestation rather than on the data not yet existing. Weaker evidence, and nothing else in the record says so.

0 error(s), 1 warning(s), 0 unverifiable
verify: OK
```

The first line says which failure catalog `verify` resolved "failure
catalog #N" citations against; this entry cites none. The warning is
correct. The test items existed before the entry was
registered, so "nobody looked at them" is your word, not something the
dates prove. The registration date in the warning is the day you run the
example.

`proofhouse report H-2026-PROMPT` prints the findings memo. Two lines in it
need a note for a prompt comparison. It counts 4 trials on `prompts`,
because the eval run itself is a row on that universe; the result recorded
3, the count before the eval. And it says the benchmark sensitivity sweep
is missing, which is true: the entry names prompt A as its one real
baseline, and the sweep is a trading check with no counterpart here.

## What the record proves, and what it does not

The record shows that the claim, the statistic, the pass mark and the code
that computes the statistic were fixed before the held-out run; that three
candidates were logged on this universe before it; that the held-out file
measured has a given hash and was measured once by this entry; and that
the verdict follows mechanically from the recorded number. It does not
prove that nobody read the test file some other way, that every prompt
tried was logged, or that B2 is better anywhere outside these 200 items.

## Regenerating the data

`proofhouse demo` copies `make_data.py` into your directory with the data.
It reads and writes the two CSV files in the folder it sits in, wherever
you run it from.

```bash
python make_data.py --check   # confirms both CSV files match the generator
python make_data.py           # rewrites them, byte for byte the same
```
