"""Multiset containment/equality with float tolerance and duplicate copies retained."""
from collections import Counter
from .values import _freeze, equal, float_columns
from .alignment import match_rows


def compare_multiset(old, new, active_columns, row_sign, result, tolerance=0):
    left = Counter(tuple(_freeze(row[i]) for i in active_columns) for row in old)
    right = Counter(tuple(_freeze(row[i]) for i in active_columns) for row in new)
    valid = left <= right if row_sign == 1 else right <= left if row_sign == -1 else left == right
    matches = sum((left & right).values())
    approximate = float_columns(old, new, active_columns, tolerance) if not valid else set()
    if approximate:
        # Closeness is not transitive: rounded keys and greedy cancellation
        # of exact matches can both discard a valid duplicate-preserving match.
        matches = match_rows(old, new, row_sign,
                             tuple(i for i in active_columns if i not in approximate),
                             lambda a, b: all(equal(a[i], b[i], tolerance) for i in active_columns))
        valid = matches == (len(new) if row_sign == -1 else len(old))
    return result("passed" if valid else "failed", "Multiset relation holds" if valid
                  else "Multiset relation violated", matches)
