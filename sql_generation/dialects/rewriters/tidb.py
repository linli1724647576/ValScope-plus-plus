"""TiDB AST rewriter."""

from .base import DialectRewriter


class TiDBRewriter(DialectRewriter):
    name = "TIDB"

    def rewrite(self, node):
        """Remove unsupported subquery predicates from JOIN ON locally.

        TiDB rejects ON-condition subqueries with:
            ON condition doesn't support subqueries yet

        The rewrite must not replace the whole ON clause, because that can drop
        ordinary join predicates and turn an equi-join into a cartesian join.
        Instead, only the smallest subquery-bearing predicate is replaced by a
        deterministic TRUE expression:

            a.id = b.id AND EXISTS(SELECT ...)
        ->  a.id = b.id AND (1 + 1 = 2)
        """
        from ast_nodes.join_node import JoinNode

        needs_rewrite = any(
            join.condition is not None and self._contains_subquery(join.condition)
            for join in node.find_all(JoinNode)
        )
        if not needs_rewrite:
            return node

        rewritten = node.copy()
        for join in rewritten.find_all(JoinNode):
            if join.condition is None or not self._contains_subquery(join.condition):
                continue
            old_condition = join.condition
            new_condition = self._rewrite_join_on_condition(old_condition)
            join.replace_child(old_condition, new_condition)
        return rewritten

    def _rewrite_join_on_condition(self, node):
        if node is None or not self._contains_subquery(node):
            return node

        node_type = node.__class__.__name__
        if node_type in {"ComparisonNode", "SubqueryNode"}:
            return self._true_predicate()
        if node_type == "LogicalNode" and getattr(node, "operator", "").upper() == "NOT":
            return self._true_predicate()
        if not hasattr(node, "iter_children"):
            return self._true_predicate()

        for child in list(node.iter_children()):
            if self._contains_subquery(child):
                node.replace_child(child, self._rewrite_join_on_condition(child))
        return node

    def _contains_subquery(self, node) -> bool:
        if node is None:
            return False

        node_type = node.__class__.__name__
        if node_type == "SubqueryNode":
            return not getattr(node, "relation_context", False)
        if node_type in {"SelectNode", "SetOperationNode", "WithNode", "WithSelectNode"}:
            return True
        if not hasattr(node, "iter_children"):
            return False
        return any(self._contains_subquery(child) for child in node.iter_children())

    @staticmethod
    def _true_predicate():
        from ast_nodes.sql_syntax_nodes import Binary, Literal

        return Binary(
            Binary(Literal("1", "number"), "+", Literal("1", "number")),
            "=",
            Literal("2", "number"),
        )
