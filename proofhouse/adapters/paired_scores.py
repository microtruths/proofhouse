# proofhouse.adapters.paired_scores — one row per test item, one score per variant
"""
Adapter for paired scores: the shape of data you get when two or more
variants (prompts, models, settings) are each scored on the same items.

The file has one row per item and one score column per variant, for example:

    item_id,score_a,score_b
    item-0001,0.712,0.744
    item-0002,0.530,0.518

The data hash is computed exactly as CSVAdapter computes it (header kept,
data rows sorted, line endings normalised), so the same file gets the same
hash whichever adapter reads it.
"""

import math

from proofhouse.adapters.csv_adapter import CSVAdapter


class PairedScoresAdapter(CSVAdapter):
    """Load per-item scores for two or more variants from one CSV file.

    The eval runner calls `load_returns()` with no arguments and reads
    `data_hash`. This class keeps that contract, so it works with
    `run_eval` unchanged.

    `load_returns()` returns a list of `(item_id, scores)` tuples, sorted
    by item id as text. `scores` is a tuple of floats in the order of
    `score_columns`. With the default columns that is
    `(item_id, (score_a, score_b))`.

    The whole file is checked when the adapter is created, so a bad file
    is refused before the runner spends anything. Each of these raises
    ValueError with a message naming the problem:

        - the file has no header or no data rows;
        - the id column or a score column is missing;
        - an item id is blank or appears twice;
        - a score is blank, not a number, or not finite (nan, inf).

    Attributes:
        path: Path to the CSV file.
        data_hash: 'sha256:<hex>', the same value CSVAdapter gives.
        data_values_hash: 'sha256:<hex>' of the items load_returns()
            gives, the value the eval runner computes from them
            (adapters.values.loaded_values_hash).
        id_column: Name of the item id column.
        score_columns: Tuple of score column names, in output order.
    """

    def __init__(self, path, id_column="item_id",
                 score_columns=("score_a", "score_b")):
        """Read and check the file.

        Args:
            path: Path to a CSV file.
            id_column: Column holding the item id.
            score_columns: Two or more columns holding numeric scores.

        Raises:
            FileNotFoundError: If the file does not exist.
            ValueError: If the file breaks any rule listed on the class.
        """
        score_columns = tuple(score_columns)
        if len(score_columns) < 2:
            raise ValueError(
                "PairedScoresAdapter needs at least two score columns to "
                "compare; got {!r}".format(score_columns))
        self.id_column = id_column
        self.score_columns = score_columns
        CSVAdapter.__init__(self, path)
        self._items = self._parse()

    def _parse(self):
        rows = self.load()
        headers = self.headers
        if not headers:
            raise ValueError(
                "{} is empty: expected a header row and at least one data "
                "row.".format(self.path))
        missing = [c for c in (self.id_column,) + self.score_columns
                   if c not in headers]
        if missing:
            raise ValueError(
                "{} has no column(s) {}. Columns found: {}.".format(
                    self.path, ", ".join(missing), ", ".join(headers)))
        if not rows:
            raise ValueError(
                "{} has a header but no data rows.".format(self.path))

        items = []
        seen = {}
        # Line numbers count the header as line 1, as an editor shows them.
        for line_no, row in enumerate(rows, start=2):
            item_id = (row.get(self.id_column) or "").strip()
            if not item_id:
                raise ValueError(
                    "{} line {}: the {} value is blank.".format(
                        self.path, line_no, self.id_column))
            if item_id in seen:
                raise ValueError(
                    "{} line {}: item id {!r} already appears on line {}. "
                    "Each item must appear once.".format(
                        self.path, line_no, item_id, seen[item_id]))
            seen[item_id] = line_no

            scores = []
            for column in self.score_columns:
                raw = (row.get(column) or "").strip()
                try:
                    value = float(raw)
                except ValueError:
                    raise ValueError(
                        "{} line {}: {} for item {!r} is {!r}, which is not "
                        "a number.".format(
                            self.path, line_no, column, item_id, raw))
                if math.isnan(value) or math.isinf(value):
                    raise ValueError(
                        "{} line {}: {} for item {!r} is {!r}. Scores must "
                        "be finite numbers.".format(
                            self.path, line_no, column, item_id, raw))
                scores.append(value)
            items.append((item_id, tuple(scores)))

        items.sort(key=lambda pair: pair[0])
        return items

    def load_returns(self):
        """Return the checked items, sorted by item id.

        Named load_returns because that is the name the eval runner calls.
        Nothing here is a return in the trading sense.

        Returns:
            List of (item_id, (score, score, ...)) tuples, one per item, in
            the order of `score_columns`.
        """
        return list(self._items)
