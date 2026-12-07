"""Virtuoso AST rewrites."""

from .base import DialectRewriter


class VirtuosoRewriter(DialectRewriter):
    name = "VIRTUOSO"

    def rewrite(self, node):
        """Translate ``CROSS JOIN ... ON`` to Virtuoso-compatible syntax.

        Virtuoso accepts an ``ON`` predicate for an ``INNER JOIN`` but does
        not accept one following ``CROSS JOIN``.  The generator can still
        produce a conditional cross join (the condition is semantically an
        inner-join predicate), so normalize only those joins here.  Bare
        ``CROSS JOIN`` nodes remain untouched.

        A copy is returned when a rewrite is needed so callers can safely
        retain and reuse the original AST.
        """
        from ast_nodes.join_node import JoinNode

        joins = list(node.find_all(JoinNode))
        if not any(
            str(join.kind).upper() == "CROSS" and join.condition is not None
            for join in joins
        ):
            return node

        rewritten = node.copy()
        for join in rewritten.find_all(JoinNode):
            if str(join.kind).upper() == "CROSS" and join.condition is not None:
                join.kind = "INNER"
        return rewritten
