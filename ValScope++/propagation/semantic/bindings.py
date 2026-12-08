"""Resolve table/column names inside exactly one SQL query scope.

Output positions are used only to read a child's contract and to describe final
result columns. References across scopes are resolved by table alias and the
visible output column name, including derived-table column alias lists.
"""

from dataclasses import dataclass

from ast_nodes.column_reference_node import ColumnReferenceNode
from ast_nodes.select_node import SelectNode
from ast_nodes.set_operation_node import SetOperationNode
from ast_nodes.subquery_node import SubqueryNode
from ast_nodes.values_node import ValuesNode
from ast_nodes.with_node import WithNode


@dataclass(frozen=True)
class BindingError(Exception):
    reason: str
    node: object
    role: str = "from"


@dataclass(frozen=True)
class ColumnBinding:
    table: str
    column: str
    scope: int | None = None


def projections(root):
    if isinstance(root, WithNode):
        return projections(root.statement)
    while isinstance(root, SetOperationNode):
        root = root.left
    return root.projections if isinstance(root, SelectNode) else []


def output_names(root):
    if isinstance(root, WithNode):
        return output_names(root.statement)
    if isinstance(root, SetOperationNode):
        return output_names(root.left)
    if isinstance(root, ValuesNode):
        # Default VALUES names depend on the dialect. Retain column positions
        # so explicit derived-table/CTE aliases can bind without guessing names.
        return [None] * root.row_width
    return [item.output_name for item in projections(root)]


class ScopeBindings:
    def __init__(self, query, ctes=None, index=None):
        self.query = query
        self.ctes = ctes
        self.index = index
        source = query.from_clause
        self.sources = ([*source.parsed_relations, *(join.relation for join in source.joins)]
                        if source else [])

    def table(self, source):
        alias = getattr(source, "alias", "")
        if hasattr(alias, "parts"):
            alias = alias.parts[-1]
        if alias:
            return alias
        name = getattr(source, "name", None)
        return name.parts[-1] if hasattr(name, "parts") else str(name or "")

    def output_names(self, source):
        inner = self.source_query(source)
        if inner is None:
            return None  # Base-table schema is not guessed from references.
        names = output_names(inner)
        # SQL permits a column alias list to rename only a prefix.
        aliases = self.ctes.columns(source) if self.ctes else source.column_aliases
        for index, alias in enumerate(aliases):
            if index < len(names):
                names[index] = alias
        return names

    def source_query(self, source):
        if self.ctes:
            return self.ctes.query(source)
        return source.query if isinstance(source, SubqueryNode) else None

    def output(self, source, index):
        names = self.output_names(source)
        if names is None or index >= len(names) or not names[index]:
            raise BindingError("unresolved_derived_column", source)
        name = names[index]
        if names.count(name) != 1:
            raise BindingError("ambiguous_derived_columns", source)
        table = self.table(source)
        if not table or sum(self.table(s) == table for s in self.sources) != 1:
            raise BindingError("ambiguous_derived_table", source)
        return ColumnBinding(table, name, id(self.query) if self.index else None)

    def outer_scope(self):
        if self.index is None:
            return None
        node = self.index.parent(self.query)
        while node is not None:
            # Ordinary derived tables and CTE definitions cannot capture
            # sibling/enclosing query aliases. Scalar subqueries can.
            if type(node).__name__ == "CommonTableExpression":
                return None
            if isinstance(node, SubqueryNode) and node.relation_context and not node.metadata.get("lateral"):
                return None
            if isinstance(node, SelectNode):
                return ScopeBindings(node, self.ctes, self.index)
            node = self.index.parent(node)
        return None

    def resolve(self, node):
        if not isinstance(node, ColumnReferenceNode):
            return None
        column, table = node.column.name, node.table_alias
        possible = []
        for source in self.sources:
            if table and self.table(source) != table:
                continue
            names = self.output_names(source)
            if names is None or column in names:
                possible.append(source)
        if not possible:
            # A locally declared alias shadows the outer alias even if its
            # output lacks this column. Only genuinely absent names can
            # resolve outward; ambiguous local names never fall through.
            shadowed = table and any(self.table(s) == table for s in self.sources)
            outer = None if shadowed else self.outer_scope()
            if outer is not None:
                return outer.resolve(node)
            raise BindingError("unresolved_column_reference", node, "expression")
        if len(possible) != 1:
            raise BindingError("ambiguous_column_reference", node, "expression")
        source = possible[0]
        names = self.output_names(source)
        if names is not None and names.count(column) != 1:
            raise BindingError("ambiguous_derived_columns", node, "expression")
        return ColumnBinding(self.table(source), column, id(self.query) if self.index else None)

    def matches(self, node, binding):
        return self.resolve(node) == binding
