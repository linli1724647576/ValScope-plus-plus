"""Lightweight semantic validation facade for generated ASTs."""

from ast_nodes import SelectNode
from ..generation.generators.utils import has_ordering


class SemanticValidator:
    """Run existing AST validation hooks as a compatibility layer."""

    def validate(self, node, ctx=None):
        if hasattr(node, "validate_all_columns"):
            valid, errors = node.validate_all_columns()
            return [] if valid else errors
        return []

    def repair(self, node, errors=None, ctx=None):
        if errors and hasattr(node, "repair_invalid_columns"):
            node.repair_invalid_columns()
        return node

    def validate_limit_ordering(self, node):
        """Reject any generated query block whose LIMIT has no effective ORDER BY."""
        for query in node.walk():
            if (isinstance(query, SelectNode)
                    and (query.limit_clause is not None or query.limit is not None)
                    and not has_ordering(query.order_by_clause)):
                raise ValueError("LIMIT requires ORDER BY in the same SELECT query block")

