"""Small static proof system. Unknown is never treated as unchanged."""

from dataclasses import dataclass
from decimal import Decimal

from ast_nodes.arithmetic_node import ArithmeticNode
from ast_nodes.column_reference_node import ColumnReferenceNode
from ast_nodes.function_call_node import FunctionCallNode
from ast_nodes.literal_node import LiteralNode
from ast_nodes.parenthesized_node import ParenthesizedNode

from ..models import Requirement


@dataclass(frozen=True)
class ValueFacts:
    """Trusted schema/domain facts supplied by the caller, not sampled data."""

    lower: Decimal | int | None = None
    upper: Decimal | int | None = None
    nonnull: bool = False

    def __post_init__(self):
        for name in ("lower", "upper"):
            if getattr(self, name) is not None:
                value = Decimal(str(getattr(self, name)))
                if not value.is_finite():
                    raise ValueError("Fact bounds must be finite")
                object.__setattr__(self, name, value)
        if self.lower is not None and self.upper is not None and self.lower > self.upper:
            raise ValueError("Fact lower bound exceeds upper bound")


class ProofContext:
    def __init__(self, columns: dict[str, ValueFacts] | None = None):
        self.columns = dict(columns or {})

    def facts(self, node):
        if isinstance(node, ParenthesizedNode):
            return self.facts(node.expression)
        if isinstance(node, LiteralNode) and str(node.data_type).lower() in {
            "number", "integer", "int", "float", "double", "decimal", "numeric",
        }:
            try:
                value = Decimal(str(node.value))
                if value.is_finite():
                    return ValueFacts(value, value, True)
            except (ValueError, ArithmeticError):
                pass
        if isinstance(node, ColumnReferenceNode):
            name = node.column.name
            key = f"{node.table_alias}.{name}" if node.table_alias else name
            return self.columns.get(key, ValueFacts(nonnull=not node.column.is_nullable))
        if isinstance(node, ArithmeticNode) and len(node.children) == 1:
            facts = self.facts(node.left)
            if node.operator == "-":
                return ValueFacts(-facts.upper if facts.upper is not None else None,
                                  -facts.lower if facts.lower is not None else None,
                                  facts.nonnull)
            if node.operator == "+":
                return facts
        if isinstance(node, ArithmeticNode) and node.operator == "*" and len(node.children) == 2:
            left, right = node.children
            nonnull = self.facts(left).nonnull and self.facts(right).nonnull
            while isinstance(left, ParenthesizedNode):
                left = left.expression
            while isinstance(right, ParenthesizedNode):
                right = right.expression
            # Only repeated column values form a square here. Identically
            # spelled function calls/subqueries can evaluate differently.
            square = (isinstance(left, ColumnReferenceNode) and isinstance(right, ColumnReferenceNode)
                      and (left.table_alias, left.column.name) == (right.table_alias, right.column.name))
            # Bounds concern successful non-NULL evaluations; SQL errors and
            # non-finite results are still handled downstream. NULL * 0 is
            # NULL, so a zero multiplier cannot prove non-nullability.
            return ValueFacts(lower=0 if square else None, nonnull=nonnull)
        if isinstance(node, FunctionCallNode):
            if node.name.upper() == "COUNT":
                return ValueFacts(lower=0, nonnull=True)
            if node.name.upper() in {"AVG", "MIN", "MAX"} and node.arguments:
                facts = self.facts(node.arguments[0])
                # Bounds survive aggregation; NOT NULL does not survive an
                # empty aggregate input, even if its argument is NOT NULL.
                return ValueFacts(facts.lower, facts.upper, False)
            if node.name.upper() == "ABS" and node.arguments:
                return ValueFacts(lower=0, nonnull=self.facts(node.arguments[0]).nonnull)
        return ValueFacts()

    def require(self, node, kind, subject):
        facts = self.facts(node)
        if kind == "nonnull":
            proved = facts.nonnull
        elif kind == "nonnegative":
            proved = facts.lower is not None and facts.lower >= 0
        elif kind == "nonpositive":
            proved = facts.upper is not None and facts.upper <= 0
        else:
            proved = False
        return Requirement(kind, subject, "proved" if proved else "unknown")
