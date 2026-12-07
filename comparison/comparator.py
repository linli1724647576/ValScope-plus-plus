"""Compare materialized query results against a final result contract."""
from decimal import Decimal
from contracts.comparison import ComparisonContract, ComparisonResult
from contracts.execution import QueryResult
from .values import _Incomparable, _freeze, order_family, compatible as values_compatible
from .validation import validate
from .multiset import compare_multiset
from .alignment import compare_aligned

def compare_results(original: QueryResult, mutated: QueryResult,
                    state: ComparisonContract, *, numeric_tolerance=0,
                    text_comparator=None) -> ComparisonResult:
    """Compare by position; expression changes may legitimately change labels.

    Matching uses unchanged columns as signatures plus an injective maximum
    matching. Visible complete group keys allow stronger keyed alignment.
    Unknown/invalid contracts and unsupported types are incomparable, never a
    database discrepancy. No string case folding, coercion or row sorting.
    Text direction requires an injected database ordering provider; temporal
    and binary values use their native order. Absolute tolerance applies to
    float equality (including set membership and unchanged columns) and numeric
    direction. Integer/Decimal-only equality remains exact.
    """
    old, new = original.rows, mutated.rows
    def result(status, reason, matches=0):
        return ComparisonResult(status, reason, len(old), len(new), matches)

    try:
        tolerance = Decimal(str(numeric_tolerance))
        if not tolerance.is_finite() or tolerance < 0:
            raise ValueError("numeric_tolerance must be finite and non-negative")
        state, excluded, active_columns, error = validate(original, mutated, state, result)
        if error is not None:
            return error
        row_sign = state.set_direction
        if row_sign == 1 and len(new) < len(old) or row_sign == -1 and len(old) < len(new):
            return result("failed", "Row count violates the set direction")
        if row_sign is None and len(old) != len(new):
            return result("failed", "Rows changed under an unchanged-set contract")
        if not state.has_value_changes:
            return compare_multiset(old, new, active_columns, row_sign, result, tolerance)

        if state.alignment not in {"group_keys", "single_row", "single_group", "unchanged_rows", "injective_rows"}:
            return result("incomparable", "Unsupported value alignment")
        if state.alignment == "unchanged_rows" and row_sign is not None:
            return result("incomparable", "Combined set/value changes need an explicit alignment")
        value_columns = set(state.value_columns)

        text_cache = {}

        def compare_text(column, left, right):
            key = column, left, right
            if key not in text_cache:
                text_cache[key] = text_comparator(column, left, right)
            return text_cache[key]

        text_order = compare_text if text_comparator is not None else None

        def compatible(a, b):
            return values_compatible(a, b, state, value_columns, excluded, tolerance, text_order)

        # Validate all affected values before attempting a matching: a failed
        # candidate edge must not hide an unsupported value in another row.
        families = {}
        for row in (*old, *new):
            for i, value in enumerate(row):
                if i in excluded:
                    continue
                if i in value_columns and value is not None:
                    family = order_family(value, text_order)
                    if i in families and families[i] != family:
                        raise _Incomparable("Affected column contains incompatible ordered types")
                    families[i] = family
                else:
                    _freeze(value)

        return compare_aligned(old, new, state, value_columns, excluded, compatible, result, tolerance)
    except _Incomparable as error:
        return result("incomparable", str(error))
