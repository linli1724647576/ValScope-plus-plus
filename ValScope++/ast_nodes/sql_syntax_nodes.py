"""Small syntax-support nodes and AST factories used by dialect parsers.

These nodes live in :mod:`ast_nodes` so dialects only own tokenization and
grammar.  They are a migration bridge while their structures are folded into
the older generation-oriented node classes in this package.
"""

from __future__ import annotations

import copy
from dataclasses import dataclass, field
from typing import Iterator

from .ast_node import ASTNode
from .column_reference_node import ColumnReferenceNode
from .literal_node import LiteralNode
from .arithmetic_node import ArithmeticNode
from .comparison_node import ComparisonNode
from .logical_node import LogicalNode
from .function_call_node import FunctionCallNode
from .case_node import CaseNode
from .select_node import SelectNode
from .table_reference_node import TableReferenceNode
from .join_node import JoinNode
from .subquery_node import SubqueryNode
from .set_operation_node import SetOperationNode
from .with_node import WithNode


class ParsedNode(ASTNode):
    """Base class for syntax nodes returned by ``Dialect.parse*``."""

    is_parsed_sql_node = True
    @property
    def meta(self) -> dict:
        metadata = getattr(self, "_meta", None)
        if metadata is None:
            metadata = {}
            self._meta = metadata
        return metadata

    @property
    def parent(self):
        return getattr(self, "_parent", None)

    @parent.setter
    def parent(self, value):
        self._parent = value

    def bind_parents(self, parent=None):
        self._parent = parent
        for child in self.iter_children():
            if isinstance(child, ParsedNode):
                child.bind_parents(self)
            else:
                child._rebind_parents(self)
        return self

    def copy(self):
        original_parent = getattr(self, "_parent", None)
        self._parent = None
        try:
            cloned = copy.deepcopy(self)
        finally:
            self._parent = original_parent
        return cloned.bind_parents()

    def iter_children(self) -> Iterator["ParsedNode"]:
        for name, value in vars(self).items():
            if name in {"_parent", "_meta"}:
                continue
            if isinstance(value, ASTNode):
                yield value
            elif isinstance(value, list):
                yield from (item for item in value if isinstance(item, ASTNode))

    def walk(self) -> Iterator["ParsedNode"]:
        yield self
        for child in self.iter_children():
            yield from child.walk()

    def find_all(self, node_type):
        return (node for node in self.walk() if isinstance(node, node_type))

    def contains_window_function(self) -> bool:
        return self._contains_function_type("window")

    def contains_aggregate_function(self) -> bool:
        return self._contains_function_type("aggregate")

    def _contains_function_type(self, expected: str) -> bool:
        """Inspect mixed parsed/legacy ASTs without requiring node_type."""
        for node in self.walk():
            metadata = getattr(node, "metadata", None) or getattr(node, "meta", {})
            function = getattr(node, "function", None)
            function_type = (
                metadata.get("func_type") if isinstance(metadata, dict) else None
            ) or getattr(function, "func_type", None)
            if str(function_type or "").lower() == expected:
                return True
        return False

    def replace_child(self, old: "ParsedNode", new: "ParsedNode" | None) -> bool:
        for name, value in vars(self).items():
            if name in {"_parent", "_meta"}:
                continue
            if value is old:
                setattr(self, name, new)
                if new is not None:
                    if isinstance(new, ParsedNode):
                        new.bind_parents(self)
                    else:
                        new._rebind_parents(self)
                old._parent = None
                return True
            if isinstance(value, list):
                for index, item in enumerate(value):
                    if item is old:
                        if new is None:
                            del value[index]
                        else:
                            value[index] = new
                            if isinstance(new, ParsedNode):
                                new.bind_parents(self)
                            else:
                                new._rebind_parents(self)
                        old._parent = None
                        return True
        return False

    def replace(self, new: "ParsedNode"):
        if self.parent is None:
            raise ValueError("Cannot replace a root node without an owning container")
        if not self.parent.replace_child(self, new):
            raise ValueError("Node is not attached to its recorded parent")
        return new

    def transform(self, callback):
        for child in list(self.iter_children()):
            replacement = child.transform(callback)
            if replacement is not child:
                self.replace_child(child, replacement)
        transformed = callback(self)
        if transformed is None:
            transformed = self
        if not isinstance(transformed, ParsedNode):
            raise TypeError("AST transform callbacks must return ParsedNode or None")
        return transformed.bind_parents(self.parent)

    def to_sql(self, dialect=None) -> str:
        raise NotImplementedError

    def sql(self, dialect=None) -> str:
        return self.to_sql(dialect)


def _clause_sql(expression: "ParsedExpression", dialect=None) -> str:
    sql = expression.to_sql(dialect)
    if not (sql.startswith("(") and sql.endswith(")")):
        return sql
    depth = 0
    for index, char in enumerate(sql):
        if char == "(":
            depth += 1
        elif char == ")":
            depth -= 1
            if depth == 0 and index != len(sql) - 1:
                return sql
    return sql[1:-1]


class ParsedStatement(ParsedNode):
    pass


class ParsedExpression(ParsedNode):
    pass


@dataclass
class Identifier(ParsedExpression):
    parts: list[str]
    quotes: list[str | None] = field(default_factory=list)

    def to_sql(self, dialect=None) -> str:
        values = []
        for index, part in enumerate(self.parts):
            quote = self.quotes[index] if index < len(self.quotes) else None
            values.append(f"{quote}{part.replace(quote, quote + quote)}{quote}" if quote else part)
        return ".".join(values)


ColumnReference = ColumnReferenceNode


Literal = LiteralNode


@dataclass
class Star(ParsedExpression):
    qualifier: Identifier | None = None

    def to_sql(self, dialect=None) -> str:
        return f"{self.qualifier.to_sql(dialect)}.*" if self.qualifier else "*"


def Unary(operator: str, expression):
    if operator.upper() == "NOT":
        return LogicalNode("NOT", expression)
    node = ArithmeticNode(operator, expression)
    node.metadata["parsed_sql"] = True
    return node


BINARY_NODE_TYPES = (ArithmeticNode, ComparisonNode, LogicalNode)


def Binary(left, operator: str, right):
    """Construct an existing ast_nodes binary-expression class."""
    normalized = operator.upper()
    if normalized in {"AND", "OR"}:
        return LogicalNode(normalized, left, right)
    if normalized in {
        "=", "<>", "!=", "<", ">", "<=", ">=", "LIKE", "NOT LIKE", "ILIKE", "NOT ILIKE",
        "RLIKE", "NOT RLIKE", "REGEXP", "NOT REGEXP", "IREGEXP", "NOT IREGEXP",
    }:
        return ComparisonNode(normalized, left, right)
    node = ArithmeticNode(operator, left, right)
    node.metadata["parsed_sql"] = True
    return node


def Between(expression, low, high, negated: bool = False):
    node = ComparisonNode("NOT BETWEEN" if negated else "BETWEEN")
    for child in (expression, low, high):
        node.add_child(child)
    return node


def IsPredicate(expression, target, negated: bool = False):
    is_null = isinstance(target, LiteralNode) and str(target.value).upper() == "NULL"
    operator = "IS NOT NULL" if negated and is_null else "IS NULL" if is_null else "IS NOT" if negated else "IS"
    node = ComparisonNode(operator)
    node.add_child(expression)
    if not is_null:
        node.add_child(target)
    node.target = target
    return node


def InPredicate(expression, values=None, query=None, negated: bool = False):
    node = ComparisonNode("NOT IN" if negated else "IN")
    node.add_child(expression)
    node.values = list(values or [])
    node.query = query
    for value in node.values:
        node.add_child(value)
    return node


def SubqueryExpression(query):
    return SubqueryNode(query, relation_context=False)


def Exists(query, negated: bool = False):
    node = ComparisonNode("NOT EXISTS" if negated else "EXISTS")
    node.query = query
    node.add_child(SubqueryExpression(query))
    return node


@dataclass
class Quantified(ParsedExpression):
    quantifier: str
    query: ParsedStatement | None = None
    values: list[ParsedExpression] = field(default_factory=list)

    def to_sql(self, dialect=None) -> str:
        content = self.query.to_sql(dialect) if self.query else ", ".join(value.to_sql(dialect) for value in self.values)
        return f"{self.quantifier} ({content})"


Function = FunctionCallNode


def Cast(expression, data_type: str):
    return FunctionCallNode("CAST", [expression, LiteralNode(data_type, "STRING")])


@dataclass
class CaseWhen(ParsedNode):
    condition: ParsedExpression
    result: ParsedExpression

    def to_sql(self, dialect=None) -> str:
        return f"WHEN {self.condition.to_sql(dialect)} THEN {self.result.to_sql(dialect)}"


def Case(operand=None, branches=None, default=None):
    node = CaseNode(operand)
    for branch in branches or []:
        node.add_when_clause(branch.condition, branch.result)
    if default is not None:
        node.set_else_clause(default)
    return node


@dataclass
class WindowFrameBound(ParsedNode):
    kind: str
    offset: ParsedExpression | None = None

    def to_sql(self, dialect=None) -> str:
        if self.offset is not None:
            return f"{self.offset.to_sql(dialect)} {self.kind}"
        return self.kind


@dataclass
class WindowFrame(ParsedNode):
    unit: str
    start: WindowFrameBound
    end: WindowFrameBound | None = None

    def to_sql(self, dialect=None) -> str:
        start = self.start.to_sql(dialect)
        if self.end is not None:
            return f"{self.unit} BETWEEN {start} AND {self.end.to_sql(dialect)}"
        return f"{self.unit} {start}"


def Window(expression, partition_by=None, order_by=None, frame=None):
    if not isinstance(expression, FunctionCallNode):
        return expression
    expression.function.func_type = "window"
    expression.metadata["func_type"] = "window"
    expression.metadata["partition_by"] = [item.sql() for item in partition_by or []]
    expression.metadata["order_by"] = [item.to_sql() for item in order_by or []]
    if frame is not None:
        expression.window_frame = frame
    return expression


@dataclass
class SelectItem(ParsedNode):
    expression: ParsedExpression
    alias: Identifier | None = None

    def to_sql(self, dialect=None) -> str:
        sql = self.expression.to_sql(dialect)
        return f"{sql} AS {self.alias.to_sql(dialect)}" if self.alias else sql

    def __iter__(self):
        """Keep legacy ``for expression, alias`` consumers compatible."""
        yield self.expression
        yield self.alias.parts[-1] if self.alias else ""

    @property
    def output_name(self) -> str | None:
        if self.alias:
            return self.alias.parts[-1]
        if isinstance(self.expression, ColumnReference):
            return self.expression.name
        return None


TableReference = TableReferenceNode


def SubqueryReference(query, alias=None, columns=None):
    return SubqueryNode(
        query,
        alias or "",
        relation_context=True,
        column_aliases=columns,
    )


Join = JoinNode


@dataclass
class OrderItem(ParsedNode):
    expression: ParsedExpression
    direction: str | None = None
    nulls: str | None = None

    def to_sql(self, dialect=None) -> str:
        sql = self.expression.to_sql(dialect)
        if self.direction:
            sql += f" {self.direction}"
        if self.nulls:
            sql += f" NULLS {self.nulls}"
        return sql


ParsedSelect = SelectNode


SetOperation = SetOperationNode


@dataclass
class CommonTableExpression(ParsedNode):
    name: Identifier
    query: ParsedStatement
    columns: list[Identifier] = field(default_factory=list)

    def to_sql(self, dialect=None) -> str:
        columns = f" ({', '.join(column.to_sql(dialect) for column in self.columns)})" if self.columns else ""
        return f"{self.name.to_sql(dialect)}{columns} AS ({self.query.to_sql(dialect)})"


WithStatement = WithNode
