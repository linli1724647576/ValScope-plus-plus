"""Independent DuckDB AST rewrites."""

from .base import DialectRewriter


class DuckDBRewriter(DialectRewriter):
    name = "DUCKDB"

    def rewrite(self, node):
        from ast_nodes.join_node import JoinNode
        from ast_nodes.subquery_node import SubqueryNode
        from ast_nodes.table_function_node import TableFunctionNode

        def is_outer_join(join):
            return join.kind.upper().replace(" OUTER", "") in {
                "LEFT", "RIGHT", "FULL"
            }

        def renderer_handles_lateral(join):
            return (isinstance(join.relation, SubqueryNode)
                    and join.relation.metadata.get("lateral")) or isinstance(join.relation, TableFunctionNode)

        needs_cross_rewrite = any(
            join.kind.upper() == "CROSS" and join.condition is not None
            for join in node.find_all(JoinNode)
        )
        needs_on_subquery_rewrite = any(
            is_outer_join(join)
            and not renderer_handles_lateral(join)
            and join.condition is not None
            and self._contains_subquery(join.condition, SubqueryNode)
            for join in node.find_all(JoinNode)
        )
        if not needs_cross_rewrite and not needs_on_subquery_rewrite:
            return node

        rewritten = node.copy()
        for join in rewritten.find_all(JoinNode):
            if (
                join.kind.upper() == "CROSS" and join.condition is not None
            ) or (
                is_outer_join(join)
                and not renderer_handles_lateral(join)
                and join.condition is not None
                and self._contains_subquery(join.condition, SubqueryNode)
            ):
                join.kind = "INNER"

        # DuckDB supports derived and LATERAL sources in CROSS/outer joins.
        # Their presence alone must not change the join kind or its semantics.
        return rewritten

    @staticmethod
    def _contains_subquery(node, subquery_type) -> bool:
        return any(isinstance(candidate, subquery_type) for candidate in node.walk())
