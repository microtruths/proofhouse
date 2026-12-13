# Contributing

proofhouse is alpha software kept up by one person on a best-effort basis.
Questions, bug reports and patches are welcome; replies may take a few days.

## Asking a question or reporting a bug

Open an issue. Say what you ran, what you expected and what happened, and
paste the output. If the tool refused something you think it should have
allowed, or allowed something it should have refused, say so in the title:
those reports come first.

`BACKLOG.md` is the list of known defects and deferred fixes. Check it
before filing; if your problem is there, a comment on why it matters to you
helps decide what gets fixed next.

## Working on the code

```bash
git clone https://github.com/microtruths/proofhouse
cd proofhouse
python -m pip install -e ".[dev]"
python -m pytest tests/ -q
```

A few rules to know early. The tests enforce all but the first:

- The code runs on Python 3.7 and later. Keep to syntax 3.7 understands;
  the test run on GitHub starts at 3.9, so it will not catch this for you.
- `schema/` and `chain/` never import from `core/`, and `core/gate.py`
  imports nothing that could make a verdict depend on when or where it
  ran.
- The agent skill exists twice, at `.claude/skills/proofhouse/SKILL.md` and
  `proofhouse/data/skill/SKILL.md`. The two files must be identical.
- `failure-catalog.md` is append-only by number. It too exists twice: a
  copy at `proofhouse/data/failure-catalog.md` ships with the package for
  `verify`, and the two must be identical.

## What a change needs

- A test that fails before the change and passes after it.
- No change to what an already-registered record means. A registry written
  by an older version must read the same way under the new one. If a change
  cannot avoid this, say so at the top of the pull request.
- Messages in plain language: what happened, and what to do next.

## What is out of scope

The tool has no opinion on whether a hypothesis is good and does not look
for strategies. Features that soften a refusal, or let validation data be
measured a second time, will be declined.
