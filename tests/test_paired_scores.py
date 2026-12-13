# tests/test_paired_scores.py — the paired-scores adapter
"""
PairedScoresAdapter reads one row per item and one score column per
variant. It must hash a file exactly as CSVAdapter does, return items
sorted by id in the documented shape, and refuse a bad file with a plain
ValueError before the runner can spend anything.
"""

import os
import shutil
import tempfile
import unittest

from proofhouse.adapters.csv_adapter import CSVAdapter
from proofhouse.adapters.paired_scores import PairedScoresAdapter


class PairedScoresAdapterTests(unittest.TestCase):

    def setUp(self):
        self.tmp = tempfile.mkdtemp()

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def _write(self, text, name="scores.csv"):
        path = os.path.join(self.tmp, name)
        with open(path, "w", newline="") as f:
            f.write(text)
        return path

    def test_returns_items_sorted_by_id_with_score_tuples(self):
        path = self._write(
            "item_id,score_a,score_b\n"
            "q-3,0.5,0.75\n"
            "q-1,0.25,0.5\n"
            "q-2,1,0\n")
        data = PairedScoresAdapter(path).load_returns()
        self.assertEqual(data, [
            ("q-1", (0.25, 0.5)),
            ("q-2", (1.0, 0.0)),
            ("q-3", (0.5, 0.75)),
        ])

    def test_load_returns_takes_no_arguments_and_returns_a_copy(self):
        # The runner calls load_returns() with no arguments.
        path = self._write("item_id,score_a,score_b\nx,0.1,0.2\n")
        adapter = PairedScoresAdapter(path)
        first = adapter.load_returns()
        first.append("junk")
        self.assertEqual(adapter.load_returns(), [("x", (0.1, 0.2))])

    def test_hash_matches_csv_adapter(self):
        path = self._write(
            "item_id,score_a,score_b\nb,0.1,0.2\na,0.3,0.4\n")
        self.assertEqual(PairedScoresAdapter(path).data_hash,
                         CSVAdapter(path).data_hash)
        self.assertTrue(
            PairedScoresAdapter(path).data_hash.startswith("sha256:"))

    def test_hash_ignores_row_order_and_line_endings(self):
        one = self._write(
            "item_id,score_a,score_b\nb,0.1,0.2\na,0.3,0.4\n", "one.csv")
        two = self._write(
            "item_id,score_a,score_b\r\na,0.3,0.4\r\nb,0.1,0.2\r\n",
            "two.csv")
        self.assertEqual(PairedScoresAdapter(one).data_hash,
                         PairedScoresAdapter(two).data_hash)

    def test_hash_changes_when_a_score_changes(self):
        one = self._write("item_id,score_a,score_b\na,0.3,0.4\n", "one.csv")
        two = self._write("item_id,score_a,score_b\na,0.3,0.5\n", "two.csv")
        self.assertNotEqual(PairedScoresAdapter(one).data_hash,
                            PairedScoresAdapter(two).data_hash)

    def test_custom_columns_and_order(self):
        path = self._write(
            "id,score_a,score_b1,score_b2\nx,0.1,0.2,0.3\n")
        adapter = PairedScoresAdapter(
            path, id_column="id", score_columns=("score_b2", "score_a"))
        self.assertEqual(adapter.load_returns(), [("x", (0.3, 0.1))])

    def test_extra_columns_are_ignored(self):
        path = self._write(
            "item_id,note,score_a,score_b\nx,hello,0.1,0.2\n")
        self.assertEqual(PairedScoresAdapter(path).load_returns(),
                         [("x", (0.1, 0.2))])

    def test_missing_file(self):
        with self.assertRaises(FileNotFoundError):
            PairedScoresAdapter(os.path.join(self.tmp, "nope.csv"))

    def test_empty_file(self):
        path = self._write("")
        with self.assertRaises(ValueError) as ctx:
            PairedScoresAdapter(path)
        self.assertIn("empty", str(ctx.exception))

    def test_header_only(self):
        path = self._write("item_id,score_a,score_b\n")
        with self.assertRaises(ValueError) as ctx:
            PairedScoresAdapter(path)
        self.assertIn("no data rows", str(ctx.exception))

    def test_missing_score_column(self):
        path = self._write("item_id,score_a\nx,0.1\n")
        with self.assertRaises(ValueError) as ctx:
            PairedScoresAdapter(path)
        self.assertIn("score_b", str(ctx.exception))
        self.assertIn("no column", str(ctx.exception))

    def test_missing_id_column(self):
        path = self._write("name,score_a,score_b\nx,0.1,0.2\n")
        with self.assertRaises(ValueError) as ctx:
            PairedScoresAdapter(path)
        self.assertIn("item_id", str(ctx.exception))

    def test_non_numeric_score(self):
        path = self._write("item_id,score_a,score_b\nx,0.1,high\n")
        with self.assertRaises(ValueError) as ctx:
            PairedScoresAdapter(path)
        message = str(ctx.exception)
        self.assertIn("not a number", message)
        self.assertIn("line 2", message)
        self.assertIn("'high'", message)

    def test_blank_score(self):
        path = self._write("item_id,score_a,score_b\nx,0.1,\n")
        with self.assertRaises(ValueError) as ctx:
            PairedScoresAdapter(path)
        self.assertIn("not a number", str(ctx.exception))

    def test_non_finite_score(self):
        for bad in ("nan", "inf", "-inf"):
            path = self._write("item_id,score_a,score_b\nx,0.1,{}\n".format(
                bad))
            with self.assertRaises(ValueError) as ctx:
                PairedScoresAdapter(path)
            self.assertIn("finite", str(ctx.exception))

    def test_duplicate_item_id(self):
        path = self._write(
            "item_id,score_a,score_b\nx,0.1,0.2\ny,0.1,0.2\nx,0.3,0.4\n")
        with self.assertRaises(ValueError) as ctx:
            PairedScoresAdapter(path)
        message = str(ctx.exception)
        self.assertIn("'x'", message)
        self.assertIn("line 4", message)
        self.assertIn("line 2", message)

    def test_blank_item_id(self):
        path = self._write("item_id,score_a,score_b\n,0.1,0.2\n")
        with self.assertRaises(ValueError) as ctx:
            PairedScoresAdapter(path)
        self.assertIn("blank", str(ctx.exception))

    def test_needs_two_score_columns(self):
        path = self._write("item_id,score_a,score_b\nx,0.1,0.2\n")
        with self.assertRaises(ValueError):
            PairedScoresAdapter(path, score_columns=("score_a",))


if __name__ == "__main__":
    unittest.main()
