"""Compare each candidate prompt with prompt A on the development set.

This is the exploration step. It reads dev_scores.csv only, never the
held-out file. Run it as often as you like: the development set is an
exploration block (segment E), and reading it spends nothing.

What it does not do is count. Each candidate you look at is a trial, and
the count lives in the ledger, so log each one with `proofhouse explore`.
The README shows the three commands.

    python explore_dev.py
"""

import importlib.util
import os
import sys

from proofhouse.adapters.paired_scores import PairedScoresAdapter

CANDIDATES = ["b1", "b2", "b3"]


def main():
    # Run from the demo directory, where `proofhouse demo` copied the files.
    path = os.path.join(os.getcwd(), "dev_scores.csv")
    if not os.path.exists(path):
        print("No dev_scores.csv here. Run this from the demo directory.")
        return 1
    # The same paired t the pinned artifact uses for the held-out set.
    spec = importlib.util.spec_from_file_location(
        "prompt_compare", os.path.join(os.getcwd(), "prompt_compare.py"))
    artifact = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(artifact)
    paired_t = artifact.paired_t

    print("Development set: each candidate minus prompt A, per item")
    print("  candidate  items  mean difference  paired t")
    for name in CANDIDATES:
        adapter = PairedScoresAdapter(
            path, score_columns=("score_a", "score_" + name))
        diffs = [s[1] - s[0] for _, s in adapter.load_returns()]
        mean, _, t = paired_t(diffs)
        print("  {:<9}  {:>5}  {:>+15.4f}  {:>8.2f}".format(
            name.upper(), len(diffs), mean, t))
    print("Each line above is one trial. Log each with proofhouse explore.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
