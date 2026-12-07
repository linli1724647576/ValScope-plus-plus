"""Window-output lineage used to omit whole output expressions from comparison.

Exclusion is a projection of results, not a SQL rewrite. Window outputs may
participate in whole-row deduplication/matching; explicit filter/group/join
dependencies still need a semantic rule.
"""

from dataclasses import dataclass

from ast_nodes.ast_node import ASTNode
from ast_nodes.column_reference_node import ColumnReferenceNode
from ast_nodes.function_call_node import FunctionCallNode
from ast_nodes.select_node import SelectNode
from ast_nodes.set_operation_node import SetOperationNode
from ast_nodes.subquery_node import SubqueryNode
from ast_nodes.with_node import WithNode

from ..semantic.bindings import BindingError, ScopeBindings


def is_window(node):
    return isinstance(node, FunctionCallNode) and (
        node.function.func_type == "window" or node.metadata.get("func_type") == "window")


def expression_nodes(root):
    """Inspect one expression without treating nested queries as its clauses."""
    seen = set()
    def visit(node):
        if not isinstance(node, ASTNode) or id(node) in seen:
            return
        seen.add(id(node))
        yield node
        if isinstance(node, (SelectNode, SetOperationNode)):
            return
        for child in node.iter_children():
            yield from visit(child)
    yield from visit(root)


@dataclass(frozen=True)
class WindowDependency(Exception):
    node: ASTNode
    role: str
    reason: str = "unsupported_window_dependency"


class OutputColumns:
    """Track omitted output positions and their consumers through column names."""

    def __init__(self, ctes=None, *, track_windows=True, label="window", index=None):
        self.cache = {}
        self.ctes = ctes
        self.index = index
        self.track_windows = track_windows
        self.label = label
        self.extra_outputs = {}
        self.fixed_windows = set()

    def mark_fixed(self, window):
        self.fixed_windows.add(id(window))
        self.cache.clear()

    def exclude(self, query, column):
        self.extra_outputs.setdefault(id(query), set()).add(column)
        self.cache.clear()

    def dependency(self, node, role):
        return WindowDependency(node, role, "unsupported_" + self.label + "_dependency")

    def sources(self, query):
        return ScopeBindings(query, self.ctes, self.index).sources

    def bindings(self, query):
        bindings = set()
        scope = ScopeBindings(query, self.ctes, self.index)
        for source in scope.sources:
            inner = scope.source_query(source)
            if inner is None:
                continue
            columns = self.outputs(inner)
            for column in columns:
                try:
                    bindings.add(scope.output(source, column))
                except BindingError as error:
                    reason = (("unresolved_" if error.reason == "unresolved_derived_column"
                               else "ambiguous_") + self.label + "_column")
                    raise WindowDependency(source, "projection", reason) from error
        return bindings

    def affected(self, expression, query):
        if expression is None:
            return False
        bindings = self.bindings(query)
        scope = ScopeBindings(query, self.ctes, self.index)
        for node in expression_nodes(expression):
            if self.track_windows and is_window(node) and id(node) not in self.fixed_windows:
                return True
            if bindings and isinstance(node, ColumnReferenceNode) and scope.resolve(node) in bindings:
                return True
            if isinstance(node, SubqueryNode) and not node.relation_context and self.outputs(node.query):
                # Scalar output depends on a window-derived value.
                return True
        return False

    def outputs(self, root):
        if id(root) in self.cache:
            return self.cache[id(root)]
        if isinstance(root, WithNode):
            columns = self.outputs(root.statement)
        elif isinstance(root, SetOperationNode):
            columns = tuple(sorted({i for query in root.queries for i in self.outputs(query)}))
        elif isinstance(root, SelectNode):
            # Star expansion is not available in the parsed AST. Refuse to
            # guess positional indices when a window appears beside a star.
            columns = tuple(i for i, p in enumerate(root.projections)
                            if i in self.extra_outputs.get(id(root), ())
                            or self.affected(p.expression, root))
            scope = ScopeBindings(root, self.ctes, self.index)
            has_source_windows = any(scope.source_query(source) is not None
                                     and self.outputs(scope.source_query(source)) for source in scope.sources)
            if (columns or has_source_windows) and any(type(p.expression).__name__ == "Star"
                                                      for p in root.projections):
                raise WindowDependency(root, "projection", "unresolved_" + self.label + "_star")
        else:
            columns = ()
        self.cache[id(root)] = columns
        return columns

    def guard(self, query):
        from .grouping import grouping_expressions
        columns = self.outputs(query)
        # Window outputs are allowed through whole-row DISTINCT. Predicate
        # projection exclusions retain their stricter dependency check.
        if columns and query.distinct and not self.track_windows:
            raise self.dependency(query, "distinct")
        for role, expression in (("where", query.where), ("having", query.having)):
            if expression is not None and self.affected(expression, query):
                raise self.dependency(expression, role)
        for expression in grouping_expressions(query):
            if self.affected(expression, query):
                raise self.dependency(expression, "group_by")
        if query.from_clause:
            for join in query.from_clause.joins:
                if self.affected(join.condition, query):
                    raise self.dependency(join, "on")
        # Output aliases / ordinals are syntax-dependent sibling references.
        aliases = {query.projections[i].output_name for i in columns}
        aliases.discard(None)
        for role, expression in (("where", query.where), ("having", query.having),
                                 ("group_by", query.group_by_clause)):
            if expression is None:
                continue
            for node in expression_nodes(expression):
                if isinstance(node, ColumnReferenceNode) and not node.table_alias and node.column.name in aliases:
                    raise self.dependency(node, role)
                if role == "group_by" and type(node).__name__ == "LiteralNode" and str(node.value) in {
                    str(i + 1) for i in columns
                }:
                    raise self.dependency(node, role)
        return columns


class WindowColumns(OutputColumns):
    """Omit window-derived outputs using the shared column lineage rules."""
