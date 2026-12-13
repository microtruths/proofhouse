# Quick-start demo

The files behind the quick start in the main README. Run the demo from an
empty directory: `proofhouse demo` copies what it needs into the current
directory, pins the artifact into `hypothesis.yaml`, and refuses to
overwrite anything.

```bash
mkdir demo && cd demo
proofhouse init
proofhouse demo
```

The main README's quick start lists every command after that, with what
each one prints and why.

| File | What it is |
|---|---|
| `example.yaml` | What `proofhouse demo` reads: the files to copy, the template, the artifact to pin, the next commands. Not copied |
| `toy_strategy.py` | The artifact: one-day momentum and its score function, both under the one pin; reads its parameters from the entry |
| `returns.csv` | Sixty days of synthetic daily returns, generated once and committed |
| `block.yaml` | One validation block covering the series |
| `hypothesis.template.yaml` | The entry, with two placeholders for the pin. `proofhouse demo` writes it as `hypothesis.yaml` with the pin filled in |
| `run_eval.py` | The eval step. There is no `proofhouse eval` command; this is the library call. No score function here: it lives in the artifact |

The verdict the demo records is stated in the main README. If you change
the threshold in `hypothesis.yaml` before registering, you will record a
different one, and the registered words will say so.
