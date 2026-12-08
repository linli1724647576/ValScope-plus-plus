"""PostgreSQL AST rewriter."""

from .base import DialectRewriter


class PostgreSQLRewriter(DialectRewriter):
    name = "POSTGRESQL"

    def rewrite(self, node):
        """Translate MariaDB-style ``CROSS JOIN ... ON`` to PostgreSQL."""
        from ast_nodes.join_node import JoinNode

        needs_rewrite = any(
            join.kind.upper() == "CROSS" and join.condition is not None
            for join in node.find_all(JoinNode)
        )
        if not needs_rewrite:
            return node

        rewritten = node.copy()
        for join in rewritten.find_all(JoinNode):
            if join.kind.upper() == "CROSS" and join.condition is not None:
                join.kind = "INNER"
        return rewritten
