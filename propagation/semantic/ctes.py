"""Lexical CTE bindings and live definition-to-reference edges, without rewriting SQL."""

from ast_nodes.subquery_node import SubqueryNode
from ast_nodes.table_reference_node import TableReferenceNode
from ast_nodes.with_node import WithNode


class CteBindings:
    def __init__(self, root):
        self.definitions = {}
        self.references = {}
        self.live = set()
        self.recursive = []

        def bind(node, environment):
            if isinstance(node, WithNode):
                scope = dict(environment)
                # Nonrecursive names become visible after their definition.
                # A same-named outer CTE remains visible inside that definition.
                if node.recursive:
                    scope.update((cte.name.parts[-1], cte) for cte in node.parsed_ctes)
                for cte in node.parsed_ctes:
                    bind(cte.query, scope)
                    scope[cte.name.parts[-1]] = cte
                bind(node.statement, scope)
                return
            if isinstance(node, TableReferenceNode) and len(node.name.parts) == 1:
                definition = environment.get(node.name.parts[-1])
                if definition is not None:
                    self.definitions[id(node)] = definition
            for child in node.iter_children():
                bind(child, environment)

        bind(root, {})

        def mark(node):
            if id(node) in self.live:
                return
            self.live.add(id(node))
            if isinstance(node, WithNode):
                if node.recursive:
                    self.recursive.append(node)
                mark(node.statement)
                return
            definition = self.definition(node)
            if definition is not None:
                self.references.setdefault(id(definition), []).append(node)
                self.live.add(id(definition))
                mark(definition.query)
            for child in node.iter_children():
                mark(child)

        mark(root)

    def definition(self, source):
        return self.definitions.get(id(source))

    def query(self, source):
        if isinstance(source, SubqueryNode):
            return source.query
        definition = self.definition(source)
        return definition.query if definition is not None else None

    def columns(self, source):
        if isinstance(source, SubqueryNode):
            return source.column_aliases
        definition = self.definition(source)
        return [column.parts[-1] for column in definition.columns] if definition is not None else []
