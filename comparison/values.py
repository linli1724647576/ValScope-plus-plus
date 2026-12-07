"""Float-aware equality and numeric, temporal, binary or database text ordering."""
from decimal import Decimal, localcontext
from datetime import date, datetime, time, timedelta
import math
from numbers import Real

class _Incomparable(Exception):
    pass

def _freeze(value):
    if isinstance(value, memoryview):
        return bytes(value)
    if isinstance(value, bytearray):
        return bytes(value)
    if isinstance(value, (list, tuple)):
        return tuple(_freeze(v) for v in value)
    if isinstance(value, dict):
        return frozenset((_freeze(k), _freeze(v)) for k, v in value.items())
    if isinstance(value, float) and math.isnan(value) or isinstance(value, Decimal) and value.is_nan():
        raise _Incomparable("NaN cannot establish an equality or ordering contract")
    try:
        hash(value)
    except TypeError:
        raise _Incomparable(f"Unsupported result value: {type(value).__name__}")
    return value

def _numeric(value):
    if isinstance(value, bool) or not isinstance(value, (Real, Decimal)):
        raise _Incomparable("Affected values must be numeric or paired NULLs")
    number = value if isinstance(value, Decimal) else Decimal(str(value))
    if not number.is_finite():
        raise _Incomparable("Non-finite affected numeric value")
    return number

def _within_tolerance(x, y, tolerance):
    with localcontext() as context:
        context.prec = max(28, len(x.as_tuple().digits) + abs(x.adjusted()) + 2,
                           len(y.as_tuple().digits) + abs(y.adjusted()) + 2)
        return abs(y - x) <= tolerance


def equal(x, y, tolerance):
    """Absolute tolerance for scalar floats; exact types retain exact equality.

    A float can be paired with another numeric type, but never with a bool,
    string or NULL. Nested driver values keep their existing frozen equality.
    """
    if _freeze(x) == _freeze(y):
        return True
    if not tolerance or not (isinstance(x, float) or isinstance(y, float)):
        return False
    if any(isinstance(v, bool) or not isinstance(v, (Real, Decimal)) for v in (x, y)):
        return False
    # NaN is rejected by _freeze; infinity only equals the same infinity.
    if any(not (v.is_finite() if isinstance(v, Decimal) else math.isfinite(v))
           for v in (x, y) if isinstance(v, (float, Decimal))):
        return False
    return _within_tolerance(_numeric(x), _numeric(y), tolerance)


def float_columns(old, new, columns, tolerance):
    """Columns that cannot safely be used as exact row matching signatures."""
    if not tolerance:
        return set()
    return {i for i in columns
            if any(isinstance(row[i], float) for rows in (old, new) for row in rows)}


def order_family(value, text_comparator=None):
    """Validate every affected value before row matching can hide bad types."""
    if isinstance(value, (Real, Decimal)) and not isinstance(value, bool):
        _numeric(value)
        return "number"
    if type(value) in (date, datetime, time, timedelta):
        return type(value)
    if isinstance(value, (bytes, bytearray, memoryview)):
        return "binary"
    if isinstance(value, str):
        if text_comparator is None:
            raise _Incomparable("Text ordering requires the database output collation")
        return "text"
    raise _Incomparable(f"Unsupported affected value type: {type(value).__name__}")


def ordered(x, y, direction, tolerance, column, text_comparator):
    family = order_family(x, text_comparator)
    if family != order_family(y, text_comparator):
        raise _Incomparable("Affected column contains incompatible ordered types")
    if family == "text":
        try:
            sign = text_comparator(column, x, y)
        except Exception as error:
            raise _Incomparable(f"Database text ordering unavailable: {error}") from error
        if type(sign) is not int or sign not in (-1, 0, 1):
            raise _Incomparable("Invalid database text ordering result")
        return sign <= 0 if direction == 1 else sign >= 0
    if family == "number":
        x, y = _numeric(x), _numeric(y)
    elif family == "binary":
        x, y = bytes(x), bytes(y)
    try:
        valid = y >= x if direction == 1 else y <= x
    except (TypeError, ValueError) as error:
        raise _Incomparable(f"Incompatible temporal ordering: {error}") from error
    if valid:
        return True
    if family != "number" or not tolerance:
        return False
    return _within_tolerance(x, y, tolerance)


def compatible(a, b, state, value_columns, excluded, tolerance, text_comparator=None):
    for i, (x, y) in enumerate(zip(a, b)):
        if i in excluded:
            continue
        if i not in value_columns:
            if not equal(x, y, tolerance):
                return False
        elif x is None or y is None:
            if x is not None or y is not None:
                return False
        else:
            if not ordered(x, y, state.direction_for(i), tolerance, i, text_comparator):
                return False
    return True
