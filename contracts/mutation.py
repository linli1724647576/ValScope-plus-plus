"""Operator contracts and the record passed to downstream stages."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import TYPE_CHECKING, Callable

if TYPE_CHECKING:
    from ast_nodes.ast_node import ASTNode


class MutationType(str, Enum):
    SET = "set"
    VALUE = "value"


class Direction(str, Enum):
    """Local direction: set inclusion or numeric order, allowing equality."""

    INCREASE = "increase"
    DECREASE = "decrease"
    CONDITIONAL = "conditional"


@dataclass(frozen=True)
class MutationOperator:
    name: str
    mutation_type: MutationType
    direction: Direction
    matches: Callable[[ASTNode], bool] = field(repr=False, compare=False)
    apply: Callable[[ASTNode], ASTNode | None] = field(repr=False, compare=False)
    direction_condition: str | None = None


@dataclass(frozen=True)
class Mutation:
    """One independent edit, with location relative to the original AST.

    AST snapshots belong to this result; downstream annotations cannot affect
    subsequent candidates. Direction has NOT been propagated to the query root.
    """

    original_sql: str
    sql: str
    operator: MutationOperator
    node_index: int
    node_id: str | None
    node_path: tuple[int, ...]
    original_ast: ASTNode = field(repr=False, compare=False)
    mutated_ast: ASTNode = field(repr=False, compare=False)
    dialect: str | None = None

    @property
    def name(self) -> str:
        return self.operator.name

    @property
    def mutation_type(self) -> MutationType:
        return self.operator.mutation_type

    @property
    def direction(self) -> Direction:
        return self.operator.direction

    def to_dict(self) -> dict:
        """JSON-compatible metadata and SQL, without ASTs or callables."""
        record = {
            "original_sql": self.original_sql,
            "sql": self.sql,
            "operator": self.name,
            "mutation_type": self.mutation_type.value,
            "direction": self.direction.value,
            "direction_scope": "local",
            "direction_condition": self.operator.direction_condition,
            "node_index": self.node_index,
            "node_id": self.node_id,
            "node_path": list(self.node_path),
        }
        if self.dialect is not None:
            record["dialect"] = self.dialect
        return record
