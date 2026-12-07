"""Duplicate-preserving maximum matching and keyed row correspondence."""
from .values import _freeze, float_columns

def _maximum_matching(edges, right_size):
    """Augmenting paths, not greedy row pairing; iterative to avoid stack limits."""
    left_match = [-1] * len(edges)
    right_match = [-1] * right_size
    matched = 0
    for start in range(len(edges)):
        queue = [start]
        seen_left = {start}
        previous_right = {}
        free = None
        for left in queue:
            for right in edges[left]:
                if right in previous_right:
                    continue
                previous_right[right] = left
                owner = right_match[right]
                if owner == -1:
                    free = right
                    break
                if owner not in seen_left:
                    seen_left.add(owner)
                    queue.append(owner)
            if free is not None:
                break
        if free is None:
            continue
        matched += 1
        while free != -1:
            left = previous_right[free]
            old = left_match[left]
            left_match[left] = free
            right_match[free] = left
            free = old
    return matched

def match_rows(old, new, row_sign, signature_columns, compatible):
    """Match copies injectively, using only exact columns to prune candidates."""
    signature = lambda row: tuple(_freeze(row[i]) for i in signature_columns)
    # Keep value comparison in original -> mutated direction for shrinking sets.
    source, target = (new, old) if row_sign == -1 else (old, new)
    buckets = {}
    for i, row in enumerate(target):
        buckets.setdefault(signature(row), []).append(i)
    edges = [[i for i in buckets.get(signature(row), ())
              if (compatible(target[i], row) if row_sign == -1 else compatible(row, target[i]))]
             for row in source]
    return _maximum_matching(edges, len(target))


def compare_aligned(old, new, state, value_columns, excluded, compatible, result, tolerance=0):
    row_sign = state.set_direction
    width = len(old[0]) if old else len(new[0]) if new else 0
    unchanged = tuple(i for i in range(width) if i not in value_columns and i not in excluded)
    approximate = float_columns(old, new, unchanged, tolerance)
    if state.alignment in {"group_keys", "single_row", "single_group"}:
        if state.alignment == "group_keys" and not state.key_columns:
            return result("incomparable", "Grouped alignment requires output keys")
        key = lambda row: tuple(_freeze(row[i]) for i in state.key_columns)
        left, right = {key(r): r for r in old}, {key(r): r for r in new}
        if len(left) != len(old) or len(right) != len(new):
            return result("incomparable", "Group keys are not unique")
        if not approximate.intersection(state.key_columns):
            valid = left.keys() <= right.keys() if row_sign == 1 else right.keys() <= left.keys() if row_sign == -1 else left.keys() == right.keys()
            if not valid:
                return result("failed", "Group existence relation violated")
            matches = left.keys() & right.keys()
            if not all(compatible(left[k], right[k]) for k in matches):
                return result("failed", "Corresponding group values violate their direction")
            return result("passed", "Joint group existence and value relation holds", len(matches))

    # Build edges within unchanged-column buckets; duplicates remain
    # separate vertices. A greedy match can incorrectly report failure.
    matches = match_rows(old, new, row_sign, tuple(i for i in unchanged if i not in approximate), compatible)
    valid = matches == (len(new) if row_sign == -1 else len(old))
    return result("passed" if valid else "failed", "Injective row/value relation holds" if valid
                  else "No duplicate-preserving row/value matching exists", matches)
