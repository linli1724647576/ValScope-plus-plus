"""MonetDB AST rewriter."""

from .base import DialectRewriter


class MonetDBRewriter(DialectRewriter):
    name = "MONETDB"

    def rewrite(self, node):
        """Apply MonetDB-specific join and nested-query rewrites."""
        from ast_nodes.join_node import JoinNode

        rewritten = node.copy()
        for join in rewritten.find_all(JoinNode):
            if join.kind.upper() == "CROSS" and join.condition is not None:
                join.kind = "INNER"
        self._remove_unsupported_nested_limits(rewritten)
        return rewritten

    def _remove_unsupported_nested_limits(self, root) -> None:
        """Remove LIMIT/OFFSET from CTE bodies and derived-table subqueries.

        MonetDB rejects LIMIT in query blocks that it lowers through CREATE VIEW.
        Scalar subqueries are intentionally not rewritten here, because the
        generator uses LIMIT 1 there to keep scalar contexts executable.
        """
        from ast_nodes.subquery_node import SubqueryNode
        from ast_nodes.with_node import WithNode

        for node in list(root.walk()):
            if isinstance(node, WithNode):
                for cte in getattr(node, "parsed_ctes", []) or []:
                    self._strip_query_limit(getattr(cte, "query", None))
                for _, select_node, _ in getattr(node, "ctes", []) or []:
                    self._strip_query_limit(select_node)
            elif isinstance(node, SubqueryNode) and getattr(node, "relation_context", False):
                self._strip_query_limit(getattr(node, "select_node", None))

    def _strip_query_limit(self, query) -> None:
        if query is None:
            return

        from ast_nodes.select_node import SelectNode
        from ast_nodes.set_operation_node import SetOperationNode
        from ast_nodes.with_node import WithNode

        if isinstance(query, SelectNode):
            self._clear_limit_attrs(query)
            return

        if isinstance(query, SetOperationNode):
            for child_query in getattr(query, "queries", []) or []:
                self._strip_query_limit(child_query)
            return

        if isinstance(query, WithNode):
            for cte in getattr(query, "parsed_ctes", []) or []:
                self._strip_query_limit(getattr(cte, "query", None))
            for _, select_node, _ in getattr(query, "ctes", []) or []:
                self._strip_query_limit(select_node)
            self._strip_query_limit(getattr(query, "statement", None))
            return

    @staticmethod
    def _clear_limit_attrs(query) -> None:
        for attr_name in ("limit", "offset", "limit_clause"):
            old_value = getattr(query, attr_name, None)
            if old_value is None:
                continue
            setattr(query, attr_name, None)
            children = getattr(query, "children", None)
            if isinstance(children, list):
                query.children = [child for child in children if child is not old_value]
