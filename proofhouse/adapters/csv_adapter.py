# proofhouse.adapters.csv_adapter — generic CSV returns adapter
"""
Phase 1 Build Plan §1a — CSV Adapter.

Parent plan §4:
    "CSV/returns ingest is the v1 path."
    "adapter API designed after adapter #2."

Loads returns/trades from CSV files, computes deterministic data hashes,
and enforces point-in-time semantics.
"""

import csv
import decimal
import hashlib
import json
import os
from datetime import datetime


def _canonical_cell(cell):
    """One cell as text, with any finite decimal number in one fixed form.

    `0.274`, `0.2740`, `2.74e-1` and `+0.274` all become the same text, and
    `-0` becomes `0`. Parsed with Decimal, never float, and written from the
    number's digits and exponent rather than through a decimal context, so
    no digit is rounded away. Any other cell is kept as its stripped text.
    """
    text = cell.strip()
    try:
        number = decimal.Decimal(text)
    except (decimal.InvalidOperation, ValueError):
        return text
    if not number.is_finite():
        return text
    if number.is_zero():
        return "0"
    sign, digits, exponent = number.as_tuple()
    digits = list(digits)
    while digits and digits[-1] == 0:
        digits.pop()
        exponent += 1
    return "{}{}E{}".format("-" if sign else "",
                            "".join(str(d) for d in digits), exponent)


def values_hash(path):
    """SHA-256 of a CSV file's values, as 'sha256:<hex>'.

    The data hash (CSVAdapter.data_hash) is of the file's text, so the same
    numbers typed differently give a new one. This is of the values: the
    file is parsed with the csv module, each cell is stripped, a cell that
    is a finite decimal number is written in one canonical form, rows with
    no content are dropped, the header row is kept first and the data rows
    are sorted. Changing any value, or dropping a row, still gives a new
    hash. Shared by every adapter in this package.

    Returns:
        str: 'sha256:<hex>', or None if the csv module cannot parse the file.
    """
    try:
        with open(path, "r", newline="") as f:
            rows = [[_canonical_cell(cell) for cell in row]
                    for row in csv.reader(f)]
    except csv.Error:
        return None
    rows = [row for row in rows if any(row)]
    if rows:
        rows = [rows[0]] + sorted(rows[1:])
    raw = json.dumps(rows, ensure_ascii=False,
                     separators=(",", ":")).encode("utf-8")
    return "sha256:" + hashlib.sha256(raw).hexdigest()


class CSVAdapter:
    """Load returns/trades data from CSV files.

    The adapter computes a deterministic SHA-256 hash of the file contents
    for provenance tracking. Hash is computed over sorted, canonical bytes
    so it's independent of OS line endings.

    Attributes:
        path: Path to the CSV file.
        data_hash: SHA-256 hash of the file contents.
        data_values_hash: SHA-256 hash of the file's values (see
            values_hash), so the same numbers typed differently match.
    """

    def __init__(self, path):
        """Initialize from a CSV file path.

        Args:
            path: Absolute path to a CSV file.

        Raises:
            FileNotFoundError: If the file does not exist.
            ValueError: If the file has no data rows. Refused here, before
                the eval runner spends any block on it: a run on an empty
                file can only fail after the block is spent.
        """
        if not os.path.exists(path):
            raise FileNotFoundError("CSV file not found: {}".format(path))
        self.path = path
        self._rows = None
        self._headers = None
        self.data_hash = self._compute_hash()
        self.data_values_hash = values_hash(path)
        self._refuse_no_data_rows()

    def _refuse_no_data_rows(self):
        """Refuse a file with no header, or a header and no data rows.

        Blank lines do not count as rows, as in the data hash.
        """
        with open(self.path, "r", newline="") as f:
            lines = [line for line in f.read().splitlines() if line.strip()]
        if not lines:
            raise ValueError(
                "{} is empty: expected a header row and at least one data "
                "row, and it has no data rows.".format(self.path))
        if len(lines) == 1:
            raise ValueError(
                "{} has a header but no data rows. A run needs at least "
                "one.".format(self.path))

    def _compute_hash(self):
        """Compute deterministic SHA-256 of the CSV file.

        Reads the file, normalizes line endings, sorts rows by all columns
        (so hash is independent of row order), and hashes the result.

        Returns:
            str: 'sha256:<hex>'
        """
        with open(self.path, "r", newline="") as f:
            content = f.read()

        # Normalize line endings and strip trailing whitespace
        lines = [line.strip() for line in content.splitlines() if line.strip()]

        if not lines:
            raw = b""
        else:
            # Keep header, sort data rows
            header = lines[0]
            data_lines = sorted(lines[1:])
            canonical = "\n".join([header] + data_lines)
            raw = canonical.encode("utf-8")

        digest = hashlib.sha256(raw).hexdigest()
        return "sha256:" + digest

    def load(self):
        """Load the CSV file into memory.

        Returns:
            List of dicts (one per row), keyed by column headers.
        """
        if self._rows is not None:
            return self._rows

        with open(self.path, "r", newline="") as f:
            reader = csv.DictReader(f)
            self._headers = reader.fieldnames
            self._rows = list(reader)

        return self._rows

    @property
    def headers(self):
        """Return the column headers."""
        if self._headers is None:
            self.load()
        return self._headers

    def load_returns(self, date_col="date", return_col="return",
                     cutoff_date=None):
        """Load returns data with optional point-in-time filtering.

        Args:
            date_col: Name of the date column.
            return_col: Name of the returns column.
            cutoff_date: Optional date string (YYYY-MM-DD). Only rows
                with date <= cutoff_date are returned. Enforces
                point-in-time semantics.

        Returns:
            List of (date_str, return_float) tuples, sorted by date.
        """
        rows = self.load()

        results = []
        for row in rows:
            date_str = row[date_col]
            ret = float(row[return_col])

            if cutoff_date is not None and date_str > cutoff_date:
                continue

            results.append((date_str, ret))

        results.sort(key=lambda x: x[0])
        return results
