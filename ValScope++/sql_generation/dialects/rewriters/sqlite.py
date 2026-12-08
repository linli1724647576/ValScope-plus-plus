"""Independent SQLite AST rewrites."""

from .base import DialectRewriter


class SQLiteRewriter(DialectRewriter):
    name = "SQLITE"

    def rewrite(self, node):
        from ast_nodes import GroupByNode, LiteralNode, SelectNode

        if not any(self._needs_global_having_group(select)
                   for select in node.find_all(SelectNode)):
            return node

        rewritten = node.copy()
        for select in rewritten.find_all(SelectNode):
            if not self._needs_global_having_group(select):
                continue
            group_by = GroupByNode()
            group_by.add_expression(LiteralNode(None, "NULL"))
            select.set_group_by_clause(group_by)
        return rewritten.bind_parents()

    @classmethod
    def _needs_global_having_group(cls, select):
        if select.having_clause is None or select.group_by_clause is not None:
            return False
        if not cls._contains_outer_aggregate(select.having_clause):
            return False
        projections = (select.projections if select.parsed_mode
                       else select.select_expressions)
        return not any(
            cls._contains_outer_aggregate(tuple(item)[0])
            for item in projections
        )

    @classmethod
    def _contains_outer_aggregate(cls, node):
        from ast_nodes import FunctionCallNode, SubqueryNode

        if isinstance(node, SubqueryNode):
            return False
        if isinstance(node, FunctionCallNode):
            function_type = (
                getattr(getattr(node, "function", None), "func_type", "")
                or (getattr(node, "metadata", {}) or {}).get("func_type", "")
            )
            if str(function_type).lower() == "aggregate":
                return True
        return any(cls._contains_outer_aggregate(child)
                   for child in node.iter_children())
