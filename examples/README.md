# Examples

The worked examples now ship inside the package, at
[`proofhouse/data/examples/`](../proofhouse/data/examples/), so they work
from a plain `pip install` with no clone.

`proofhouse demo` writes one into the current directory and pins its
artifact into `hypothesis.yaml`. `proofhouse demo --list` lists them.

- [`quickstart`](../proofhouse/data/examples/quickstart/README.md): the
  README's quick start. `proofhouse demo`.
- [`prompts`](../proofhouse/data/examples/prompts/README.md): does prompt B
  beat prompt A on a held-out test set? `proofhouse demo --example prompts`.
