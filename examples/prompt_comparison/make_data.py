"""Write the example's two data files. The data is synthetic.

Nothing here came from a real model or a real prompt. This script makes it
up with Python's seeded random number generator, so anyone can see how the
numbers were made and regenerate both files byte for byte:

    python make_data.py            # writes dev_scores.csv and test_scores.csv
    python make_data.py --check    # exits 1 if the committed files differ

The story the numbers tell:

- Each item (a question, say) has its own difficulty, shared by every
  prompt. Each prompt's score on an item is that difficulty plus the
  prompt's true advantage plus its own noise, kept between 0 and 1.
- Three candidate prompts, B1, B2 and B3, were each compared with the
  current prompt A on a development set of 200 items. All three are truly
  a little better than A, by about the same small amount.
- B2 looked best on the development set and was chosen. The held-out test
  set, 200 different items, scores only A and B2.

The lesson: picking the best of three on the same data flatters the winner.
B2's development-set advantage is partly luck, so its held-out advantage is
smaller. The held-out number is the honest one, because the choice was made
before those items were read.

The data was generated to make the walkthrough's point. The true effects,
the noise and the seed were chosen so the shrinkage is easy to see and the
held-out gate passes. We searched a few thousand seeds and kept one that
shows the point plainly: B1 and B3 land near their true advantage and B2
lands well above it. Roughly one seed in three hundred looks like this.
With another seed the shrinkage is usually smaller than shown here
(picking the best of three similar prompts inflates the winner by somewhat
under one standard error on average), and the gate can fail. The gate threshold in hypothesis.template.yaml was not tuned on these
numbers; the generator was tuned around it.
"""

import os
import random
import sys

HERE = os.path.dirname(os.path.abspath(__file__))

SEED = 20263558
N_DEV = 200
N_TEST = 200

# Each item's difficulty: the score an average prompt gets on it.
DIFFICULTY_MEAN = 0.60
DIFFICULTY_SD = 0.15

# Per-prompt, per-item noise around that difficulty.
NOISE_SD = 0.10

# The true advantage of each candidate over prompt A. Small and similar.
TRUE_ADVANTAGE = {"b1": 0.020, "b2": 0.025, "b3": 0.020}

DEV_FILE = "dev_scores.csv"
TEST_FILE = "test_scores.csv"


def _clip(x):
    return min(1.0, max(0.0, x))


def _score(rng, difficulty, advantage):
    return _clip(difficulty + advantage + rng.gauss(0.0, NOISE_SD))


def make_rows(rng, n, prefix, prompts):
    """One row per item: item id, then a score for each prompt."""
    rows = []
    for i in range(1, n + 1):
        difficulty = rng.gauss(DIFFICULTY_MEAN, DIFFICULTY_SD)
        scores = [_score(rng, difficulty, TRUE_ADVANTAGE.get(p, 0.0))
                  for p in prompts]
        rows.append(["{}-{:04d}".format(prefix, i)]
                    + ["{:.3f}".format(s) for s in scores])
    return rows


def render(header, rows):
    lines = [",".join(header)] + [",".join(r) for r in rows]
    return "\n".join(lines) + "\n"


def build():
    """Return {filename: text} for both files. Same seed, same bytes."""
    rng = random.Random(SEED)
    dev = make_rows(rng, N_DEV, "dev", ["a", "b1", "b2", "b3"])
    # The held-out set is scored on A and the chosen candidate only. The
    # column is named score_b because the entry is about "the chosen
    # prompt", not about B2 by name; the entry's parameters say which.
    test = make_rows(rng, N_TEST, "test", ["a", "b2"])
    return {
        DEV_FILE: render(
            ["item_id", "score_a", "score_b1", "score_b2", "score_b3"], dev),
        TEST_FILE: render(["item_id", "score_a", "score_b"], test),
    }


def main(argv):
    out_dir = HERE
    files = build()
    if "--check" in argv:
        differ = []
        for name, text in sorted(files.items()):
            path = os.path.join(out_dir, name)
            with open(path, newline="") as f:
                if f.read() != text:
                    differ.append(name)
        if differ:
            print("Differs from the generator: {}".format(", ".join(differ)))
            return 1
        print("Both files match the generator.")
        return 0
    for name, text in sorted(files.items()):
        with open(os.path.join(out_dir, name), "w", newline="") as f:
            f.write(text)
        print("Wrote {}".format(name))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
