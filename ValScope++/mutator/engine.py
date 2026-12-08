"""Lazily materialize independent single-candidate mutations."""

from __future__ import annotations

from collections.abc import Iterable, Iterator

from ast_nodes.ast_node import ASTNode
from sql_generation.dialects.registry import get_dialect

from contracts.mutation import Mutation, MutationOperator
from .registry import default_operators


def _walk(root: ASTNode):
    """Visit each object once and record a reproducible structural path."""
    seen = set()

    def visit(node, path):
        if id(node) in seen:
            return
        seen.add(id(node))
        yield node, path
        for index, child in enumerate(node.iter_children()):
            yield from visit(child, (*path, index))

    yield from visit(root, ())


class Mutator:
    """Use one registry for set/value operators, without a mode switch.

    next(iterator) copies and edits ONE candidate. The generator pauses at
    yield until the caller finishes downstream work and requests the next.
    Every edit starts from the original, never from the previous mutant.
    """

    def __init__(self, dialect: str = "MYSQL", *, db_config: dict | None = None,
                 operators: Iterable[MutationOperator] | None = None):
        self.dialect = get_dialect(dialect, db_config)
        self.operators = tuple(default_operators() if operators is None else operators)
        names = [operator.name for operator in self.operators]
        if len(names) != len(set(names)):
            raise ValueError("Mutation operator names must be unique")

    def mutate(self, sql: str) -> Iterator[Mutation]:
        source = self.dialect.rewrite(self.dialect.parse_one(sql)).bind_parents()
        original_sql = self.dialect.render(source)
        for index, (node, path) in enumerate(_walk(source)):
            for operator in self.operators:
                if not operator.matches(node):
                    continue
                if (operator.name == "inner_join_to_left"
                        and getattr(getattr(node, "relation", None), "metadata", {}).get("lateral")
                        and not self.dialect.supports_lateral_join_type("LEFT")):
                    continue
                # Copy only after the preceding candidate has been consumed.
                mutated = source.copy()
                target = list(_walk(mutated))[index][0]
                replacement = operator.apply(target)
                if replacement is not None and replacement is not target:
                    if target.parent is None:
                        mutated = replacement
                    elif not target.parent.replace_child(target, replacement):
                        raise ValueError(f"Cannot replace target for {operator.name}")
                mutated.bind_parents()
                mutated_sql = self.dialect.render(mutated)
                if mutated_sql == original_sql:
                    continue
                yield Mutation(
                    original_sql=original_sql, sql=mutated_sql, operator=operator,
                    node_index=index, node_id=getattr(node, "id", None), node_path=path,
                    original_ast=source.copy(), mutated_ast=mutated,
                    dialect=self.dialect.name,
                )
