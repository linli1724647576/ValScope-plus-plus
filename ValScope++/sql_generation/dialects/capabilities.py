"""Dialect feature flags used during generation and rendering."""

from dataclasses import dataclass, field
from typing import Set


@dataclass(frozen=True)
class DialectCapabilities:
    supports_temporary_table_as: bool = True
    supports_cte: bool = True
    supports_foreign_keys: bool = True
    supports_subqueries_in_join: bool = True
    supports_subqueries_in_join_condition: bool = True
    supports_quantified_subqueries: bool = True
    supports_lateral_derived: bool = False
    lateral_join_types: Set[str] = field(default_factory=lambda: {"INNER", "LEFT", "CROSS"})
    table_functions: Set[str] = field(default_factory=set)
    generation_syntax: Set[str] = field(default_factory=set)
    supports_share_lock_mode: bool = False
    supports_union_operator: bool = True
    supports_ordered_set_left_operand: bool = True
    supports_except_operator: bool = True
    supports_intersect_operator: bool = True
    supports_native_json: bool = True
    supports_math_equivalence_transformations: bool = True
    unsupported_functions: Set[str] = field(default_factory=set)
