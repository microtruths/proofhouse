# The example's pinned artifact. proofhouse pins this file by hash at
# registration and refuses to run any other file, or this file edited.
#
# Two functions live here, and the pin covers both:
#
#   run(data, parameters)                         the comparison
#   score_fn(predictions, outcomes, trial_count)  the gated statistic
#
# `data` comes from PairedScoresAdapter: a list of
# (item_id, (score_a, score_b)) tuples, sorted by item id. Prompt A is the
# current prompt, prompt B the candidate chosen on the development set.
#
# `parameters` is signal.parameters from the registered entry. The artifact
# reads them as arguments, never as constants written into this file.
#
# `trial_count` arrives from the runner, which read it from the ledger: the
# number of variants logged on this universe before the held-out run. The
# score function records it and does not compute its own.
#
# The statistic is the standard one for paired scores: take B minus A on
# each item, then a paired t statistic on those differences, with a
# one-sided p-value for "B is better".

import math

from proofhouse.eval.stats import p_from_t
from proofhouse.eval.types import Diagnostics, ScoredResult


def run(data, parameters):
    """Return (predictions, outcomes): B's scores and A's scores, per item.

    The runner's names are general. Here "predictions" are the candidate
    prompt's scores and "outcomes" the baseline prompt's scores, item by
    item, in the same order. polarity 1 tests "B beats A"; -1 would test
    the reverse, and is fixed at registration.
    """
    polarity = parameters.get("polarity", 1)
    if polarity not in (1, -1):
        raise ValueError("polarity must be 1 or -1; got {!r}".format(polarity))
    a_scores = [scores[0] for _, scores in data]
    b_scores = [scores[1] for _, scores in data]
    if polarity == 1:
        return b_scores, a_scores
    return a_scores, b_scores


def paired_t(differences):
    """Mean, sample standard deviation and t statistic of the differences."""
    n = len(differences)
    if n < 2:
        raise ValueError("A paired t needs at least 2 items; got {}".format(n))
    mean = sum(differences) / float(n)
    var = sum((d - mean) ** 2 for d in differences) / float(n - 1)
    sd = math.sqrt(var)
    if sd == 0.0:
        raise ValueError("Every difference is the same; the t statistic is "
                         "undefined.")
    t = mean / (sd / math.sqrt(n))
    return mean, sd, t


def score_fn(predictions, outcomes, trial_count):
    """Turn the per-item scores into a gate-evaluable result."""
    if len(predictions) != len(outcomes):
        raise ValueError("predictions and outcomes differ in length")
    differences = [b - a for b, a in zip(predictions, outcomes)]
    n = len(differences)
    mean, sd, t = paired_t(differences)
    p = p_from_t(t, n - 1, "one-sided")
    scored = ScoredResult(
        statistic="paired_t",
        value=t,
        trial_count=trial_count,
        p_value=p,
        n_effective=n,
        n_effective_basis="one test item; the items are independent draws "
                          "in this synthetic set, and each prompt was scored "
                          "once per item",
        metadata={
            "n": n,
            "mean_difference": round(mean, 6),
            "sd_difference": round(sd, 6),
            "df": n - 1,
        },
    )
    diagnostics = Diagnostics()
    diagnostics.add("mean_score_b", sum(predictions) / float(n))
    diagnostics.add("mean_score_a", sum(outcomes) / float(n))
    diagnostics.add("items_b_better", sum(1 for d in differences if d > 0))
    diagnostics.add("items_tied", sum(1 for d in differences if d == 0))
    return scored, diagnostics
