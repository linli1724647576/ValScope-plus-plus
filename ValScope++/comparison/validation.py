"""Result shape and contract validation before any matching."""
from dataclasses import replace


def validate(original, mutated, state, result):
    old, new = original.rows, mutated.rows
    width = len(original.columns)
    if width != len(mutated.columns) or any(len(row) != width for row in (*old, *new)):
        return None, None, None, result("failed", "Result column counts differ")
    if state.domain != "relation":
        return None, None, None, result("incomparable", "Root contract is not a relation")
    pairs = state.column_directions
    if (any(not isinstance(pair, (tuple, list)) or len(pair) != 2 for pair in pairs)
            or any(type(d) is not int or d not in (-1, 1) for _, d in pairs)):
        return None, None, None, result("incomparable", "Invalid per-column directions")
    positions = tuple(i for i, _ in pairs)
    indices = (*state.value_columns, *state.key_columns, *state.excluded_columns, *positions)
    if any(type(i) is not int or i < 0 or i >= width for i in indices):
        return None, None, None, result("incomparable", "Contract contains an invalid column index")
    if any(len(set(columns)) != len(columns) for columns in (
        state.value_columns, state.key_columns, state.excluded_columns,
    )):
        return None, None, None, result("incomparable", "Contract contains repeated column indices")
    excluded = set(state.excluded_columns)
    if pairs and (len(set(positions)) != len(positions) or set(positions) != set(state.value_columns)
                  or state.value_direction is not None and any(d != state.value_direction for _, d in pairs)):
        return None, None, None, result("incomparable", "Per-column directions and affected columns disagree")
    if excluded & set(state.key_columns):
        return None, None, None, result("incomparable", "Alignment key is excluded from comparison")
    active_columns = tuple(i for i in range(width) if i not in excluded)
    # Keep physical column positions in artifacts/contracts; only project
    # values used by comparison. Row counts and duplicate copies survive.
    values = tuple(i for i in state.value_columns if i not in excluded)
    if state.value_columns and not values:
        state = replace(state, value_direction=None, value_columns=(), column_directions=())
    elif values != state.value_columns:
        state = replace(state, value_columns=values,
                        column_directions=tuple((i, d) for i, d in pairs if i in values))
    if set(state.value_columns) & set(state.key_columns):
        return None, None, None, result("incomparable", "Group key is also marked as a changing value")
    if state.has_value_changes != bool(state.value_columns):
        return None, None, None, result("incomparable", "Value direction and affected columns disagree")
    if state.alignment not in {"identical_values", "group_keys", "single_row", "single_group", "unchanged_rows", "injective_rows"}:
        return None, None, None, result("incomparable", "Unsupported alignment")
    if state.alignment == "single_row" and (len(old) != 1 or len(new) != 1):
        return None, None, None, result("failed", "Fixed single-row contract violated")
    if state.alignment == "single_group" and (len(old) > 1 or len(new) > 1):
        return None, None, None, result("failed", "Single-group contract violated")
    return state, excluded, active_columns, None
