"""Export a proved root state without exposing AST analysis to comparison."""

from contracts.comparison import ComparisonContract

from .models import PropagationState


def build_comparison_contract(state: PropagationState) -> ComparisonContract:
    return ComparisonContract(
        set_direction=state.set_direction,
        value_direction=state.value_direction,
        domain=state.domain,
        value_columns=state.value_columns,
        key_columns=state.key_columns,
        alignment=state.alignment,
        excluded_columns=state.excluded_columns,
        column_directions=state.column_directions,
    )
