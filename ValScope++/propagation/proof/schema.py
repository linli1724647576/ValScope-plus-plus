"""Declared column facts bound through lexical scopes and query outputs."""

from ..semantic.grouping import is_grouped
from dataclasses import replace

from ast_nodes.column_reference_node import ColumnReferenceNode
from ast_nodes.function_call_node import FunctionCallNode
from ast_nodes.join_node import JoinNode
from ast_nodes.parenthesized_node import ParenthesizedNode
from ast_nodes.select_node import SelectNode
from ast_nodes.set_operation_node import SetOperationNode
from ast_nodes.with_node import WithNode

from ..semantic.bindings import ScopeBindings, projections
from ..proof.context import ProofContext, ValueFacts


class SchemaFacts:
    """Immutable snapshot of connector metadata, matched without case guessing."""

    def __init__(self, columns=()):
        self.tables = {}
        self.types = {}
        for entry in columns:
            table = entry["table"]
            key = (table,) if isinstance(table, str) else tuple(table)
            self.tables.setdefault(key, {})[entry["column"]] = ValueFacts(nonnull=entry["nonnull"])
            self.types.setdefault(key, {})[entry["column"]] = entry.get("data_type", "unknown")

    def columns(self, source):
        return self._lookup(self.tables, source)

    def column_types(self, source):
        return self._lookup(self.types, source)

    def _lookup(self, tables, source):
        name = getattr(source, "name", None)
        parts = tuple(name.parts) if hasattr(name, "parts") else ()
        if not parts:
            return None
        matches = [columns for table, columns in tables.items()
                   if len(table) >= len(parts) and table[-len(parts):] == parts]
        return matches[0] if len(matches) == 1 else None


class SchemaProofContext(ProofContext):
    def __init__(self, proof, schema, index, ctes, mutation):
        super().__init__(proof.columns)
        self.schema, self.index, self.ctes, self.mutation = schema, index, ctes, mutation
        self.active = set()

    def facts(self, node):
        if id(node) in self.active:
            return ValueFacts()
        self.active.add(id(node))
        try:
            if isinstance(node, ParenthesizedNode):
                return self.facts(node.expression)
            if isinstance(node, ColumnReferenceNode):
                key = f"{node.table_alias}.{node.column.name}" if node.table_alias else node.column.name
                if key in self.columns:
                    return self.columns[key]  # Existing caller-supplied trusted facts.
                return self.column(node)
            value = super().facts(node)
            if (isinstance(node, FunctionCallNode) and node.name.upper() in {"MIN", "MAX", "AVG", "SUM"}
                    and node.arguments):
                query = self.query(node)
                # Every emitted ordinary group contains input rows. With a
                # non-NULL argument, SUM (also DISTINCT) cannot be all-NULL.
                # Global SUM retains the empty-input NULL possibility.
                if query is not None and is_grouped(query) and node.function.func_type == "aggregate":
                    return replace(value, nonnull=self.facts(node.arguments[0]).nonnull)
            return value
        finally:
            self.active.remove(id(node))

    def query(self, node):
        while node is not None and not isinstance(node, SelectNode):
            node = self.index.parent(node)
        return node

    def nullable_sources(self, query):
        source = query.from_clause
        if source is None:
            return set()
        prefix = list(source.parsed_relations)
        nullable = set()
        target = self.index.nodes[self.mutation.node_path]
        for join in source.joins:
            kind = join.kind.upper().split()[0]
            # Facts must hold for both snapshots of the one edited query.
            if join is target and self.mutation.name == "inner_join_to_left":
                kind = "LEFT"
            if kind in {"RIGHT", "FULL"}:
                nullable.update(id(s) for s in prefix)
            if kind in {"LEFT", "FULL"}:
                nullable.add(id(join.relation))
            prefix.append(join.relation)
        return nullable

    def source_columns(self, scope, source):
        if scope.source_query(source) is not None:
            return scope.output_names(source)
        columns = self.schema.columns(source)
        return list(columns) if columns is not None else None

    def column(self, node):
        query = self.query(node)
        # Resolve the nearest lexical owner first. Never borrow facts from
        # an outer alias shadowed by an inner table or missing inner column.
        while query is not None:
            scope = ScopeBindings(query, self.ctes)
            sources = []
            unknown = False
            for source in scope.sources:
                if node.table_alias and scope.table(source) != node.table_alias:
                    continue
                names = self.source_columns(scope, source)
                if names is None:
                    unknown = True
                    if node.table_alias:
                        return ValueFacts()
                elif node.column.name in names:
                    sources.append(source)
                elif node.table_alias:
                    return ValueFacts()
            if len(sources) == 1 and not unknown:
                source = sources[0]
                if id(source) in self.nullable_sources(query):
                    return ValueFacts()
                inner = scope.source_query(source)
                if inner is None:
                    return self.schema.columns(source).get(node.column.name, ValueFacts())
                names = scope.output_names(source)
                if names.count(node.column.name) != 1:
                    return ValueFacts()
                return self.output(inner, names.index(node.column.name))
            if sources or unknown:
                return ValueFacts()
            parent = self.index.parent(query)
            query = self.query(parent) if parent is not None else None
        return ValueFacts()

    def output(self, root, position):
        if isinstance(root, WithNode):
            return self.output(root.statement, position)
        if isinstance(root, SetOperationNode):
            # Set-operation coercions may alter domains; only retain common
            # nullability, with EXCEPT governed by its left output.
            branches = root.queries[:1] if root.operator.upper().startswith("EXCEPT") else root.queries
            return ValueFacts(nonnull=bool(branches) and all(self.output(q, position).nonnull for q in branches))
        items = projections(root)
        return self.facts(items[position].expression) if position < len(items) else ValueFacts()
