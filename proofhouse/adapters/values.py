# proofhouse.adapters.values — a hash of the data a run reads
"""
The values hash: one definition, used by the eval runner and by every
adapter's `data_values_hash` attribute.

The data hash (CSVAdapter.data_hash) is of the file's text. Two files can
hold different text and give the artifact exactly the same data: the same
numbers with a trailing zero, columns in another order, an extra column the
adapter never reads, digits past what a float holds. This hash is of the
data the adapter returned, the object the runner passes to the artifact, so
those count as the same data.

The canonical form:

  - a list or a tuple is a list; at the top level its rows are sorted, so
    reordering rows is the same data (as with the data hash);
  - a dict has its keys sorted; keys must be strings;
  - a string is stripped of surrounding whitespace;
  - a number (int, float, Decimal) is written in one form, so 1, 1.0 and
    Decimal("1.00") are equal and -0.0 is 0. A float is read through its
    shortest round-trip repr, so 0.1 is 0.1 and not the binary expansion;
  - None and booleans are kept as they are, and stay distinct from 0 and 1;
  - a string and a number with the same digits are different values.

Any other type (a date object, a numpy array, a DataFrame, a generator) is
not handled: `loaded_values_hash` returns None, and the runner then falls
back to the adapter's own `data_values_hash` attribute if it has one. Data
that is None or empty has no values hash either.

Any value changed, a row dropped or added, or a date typed in another form
still gives a new hash.
"""

import decimal
import hashlib
import json
import numbers


class _Unsupported(Exception):
    """The data holds a type the canonical form does not handle."""


def _number(value):
    """One text form for a number: 'n:<digits>E<exponent>', or a tag for
    nan and the infinities."""
    if isinstance(value, float):
        number = decimal.Decimal(repr(value))
    elif isinstance(value, decimal.Decimal):
        number = value
    else:
        number = decimal.Decimal(int(value))
    if number.is_nan():
        return "n:nan"
    if number.is_infinite():
        return "n:-inf" if number.is_signed() else "n:inf"
    if number.is_zero():
        return "n:0"
    sign, digits, exponent = number.as_tuple()
    digits = list(digits)
    while digits and digits[-1] == 0:
        digits.pop()
        exponent += 1
    return "n:{}{}E{}".format("-" if sign else "",
                              "".join(str(d) for d in digits), exponent)


def _canonical(value):
    if value is None or isinstance(value, bool):
        return value
    if isinstance(value, str):
        return "s:" + value.strip()
    if isinstance(value, (float, decimal.Decimal, numbers.Integral)):
        return _number(value)
    if isinstance(value, (list, tuple)):
        return [_canonical(item) for item in value]
    if isinstance(value, dict):
        out = {}
        for key, item in value.items():
            if not isinstance(key, str):
                raise _Unsupported(type(key).__name__)
            out[key] = _canonical(item)
        return out
    raise _Unsupported(type(value).__name__)


def _dumps(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=False)


def canonical_values(data):
    """The canonical form of loaded data, or None if a type is not handled.

    At the top level a list or tuple has its rows sorted.
    """
    try:
        canonical = _canonical(data)
    except (_Unsupported, RecursionError, decimal.InvalidOperation,
            ValueError, OverflowError):
        return None
    if isinstance(canonical, list):
        canonical = sorted(canonical, key=_dumps)
    return canonical


def loaded_values_hash(data):
    """SHA-256 of the canonical form of loaded data, as 'sha256:<hex>'.

    Returns None when the data holds a type the canonical form does not
    handle, and when nothing was loaded (None, or an empty list or dict):
    "nothing" is not data two runs can share, and an adapter that returns
    nothing because the script reads its data another way must not make
    every such run the same data.
    """
    canonical = canonical_values(data)
    if canonical is None or canonical == [] or canonical == {}:
        return None
    raw = _dumps(canonical).encode("utf-8")
    return "sha256:" + hashlib.sha256(raw).hexdigest()
