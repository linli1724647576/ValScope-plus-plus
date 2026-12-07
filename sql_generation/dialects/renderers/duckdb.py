"""Independent DuckDB SQL renderer."""

import re
from typing import Any, Optional
from .base import DialectRenderer


class DuckDBRenderer(DialectRenderer):
    name = "DUCKDB"
    identifier_quote = '"'

    def render_lateral_relation(self, sql: str) -> str:
        return "LATERAL " + sql

    def render_join_node(self, node) -> str:
        from ast_nodes.subquery_node import SubqueryNode
        from ast_nodes.table_function_node import TableFunctionNode
        from ast_nodes.select_node import SelectNode
        from ast_nodes.set_operation_node import SetOperationNode
        from ast_nodes.with_node import WithNode

        relation = node.relation
        lateral = (isinstance(relation, SubqueryNode)
                   and relation.metadata.get("lateral")) or isinstance(relation, TableFunctionNode)
        kind = node.kind.upper().replace(" OUTER", "")
        if not lateral or node.condition is None or kind not in {"INNER", "LEFT"}:
            return super().render_join_node(node)

        alias = getattr(relation, "alias", "")
        alias_name = alias if isinstance(alias, str) else alias.parts[-1]
        contains_subquery = any(isinstance(child, (SubqueryNode, SelectNode, SetOperationNode, WithNode))
                                for child in node.condition.walk())
        if not contains_subquery and (kind == "INNER" or self._lateral_on_supported(node.condition, alias_name)):
            return super().render_join_node(node)

        # Filter the completed RHS relation, after its aggregation, windows and
        # LIMIT. ON TRUE then preserves unmatched left rows without dropping or
        # weakening the original predicate. Rendering never edits the input AST.
        relation_sql = self.render_node(relation)
        predicate_sql = self._strip_clause_parentheses(self.render_node(node.condition))
        prefix = "LEFT " if kind == "LEFT" else ""
        sql = f"{prefix}JOIN LATERAL (SELECT * FROM {relation_sql} WHERE {predicate_sql})"
        if alias:
            alias_node = getattr(relation, "alias_node", None)
            alias_sql = (self.render_node(alias_node) if alias_node is not None
                         else alias if isinstance(alias, str) else self.render_node(alias))
            sql += f" AS {alias_sql}"
        return sql + " ON TRUE"

    def _lateral_on_supported(self, node, right_alias):
        from ast_nodes.column_reference_node import ColumnReferenceNode
        from ast_nodes.comparison_node import ComparisonNode
        from ast_nodes.literal_node import LiteralNode
        from ast_nodes.logical_node import LogicalNode
        from ast_nodes.parenthesized_node import ParenthesizedNode

        if isinstance(node, ParenthesizedNode):
            return self._lateral_on_supported(node.expression, right_alias)
        if isinstance(node, LiteralNode):
            return node.value is True or (str(node.data_type).upper() in {"BOOL", "BOOLEAN", "WORD"}
                                          and str(node.value).upper() == "TRUE")
        if isinstance(node, LogicalNode) and node.operator.upper() == "AND":
            return all(self._lateral_on_supported(child, right_alias) for child in node.children)
        if not isinstance(node, ComparisonNode) or node.operator.upper() not in {
            "=", "<>", "!=", "<", "<=", ">", ">=", "IS DISTINCT FROM", "IS NOT DISTINCT FROM",
        } or len(node.children) != 2:
            return False

        def side(expression):
            columns = [child for child in expression.walk() if isinstance(child, ColumnReferenceNode)]
            if not columns or any(not column.table_alias for column in columns):
                return None
            sides = {"right" if column.table_alias == right_alias else "left" for column in columns}
            return next(iter(sides)) if len(sides) == 1 else None

        return {side(node.left), side(node.right)} == {"left", "right"}

    def render_table_function(self, node) -> str:
        return self._render_table_function_sql(node)

    def create_database_sql(self, db_name: str) -> str: return ""
    def use_database_sql(self, db_name: str) -> str: return ""
    def drop_database_sql(self, db_name: str) -> str: return ""
    def session_settings_sql(self) -> str: return "SET TimeZone='UTC';"

    @staticmethod
    def normalize_cast_type(target_type: str) -> str:
        normalized = " ".join(str(target_type or "").upper().split())
        base = normalized.split("(", 1)[0].strip()
        integer_base = base.removesuffix(" UNSIGNED").removesuffix(" SIGNED")

        integer_types = {
            "TINYINT": "TINYINT",
            "SMALLINT": "SMALLINT",
            "MEDIUMINT": "INTEGER",
            "INT": "INTEGER",
            "INTEGER": "INTEGER",
            "BIGINT": "BIGINT",
            "YEAR": "SMALLINT",
        }
        if integer_base in integer_types:
            return "UBIGINT" if "UNSIGNED" in base else integer_types[integer_base]
        if base == "SIGNED":
            return "BIGINT"
        if base == "UNSIGNED":
            return "UBIGINT"
        if base in {"FLOAT", "DOUBLE", "DOUBLE PRECISION", "REAL"}:
            return "DOUBLE" if "(" in normalized or base.startswith("DOUBLE") else base
        if base in {"DECIMAL", "NUMERIC"}:
            suffix = normalized[len(base):]
            return "DECIMAL" + suffix
        if base in {
            "CHAR", "CHARACTER", "VARCHAR", "NCHAR", "NVARCHAR", "STRING",
            "TEXT", "TINYTEXT", "MEDIUMTEXT", "LONGTEXT", "ENUM", "SET",
        }:
            return "VARCHAR"
        if base in {
            "BINARY", "VARBINARY", "BLOB", "TINYBLOB", "MEDIUMBLOB",
            "LONGBLOB", "BYTEA",
        }:
            return "BLOB"
        if base == "BIT":
            return "BIT"
        aliases = {
            "BOOL": "BOOLEAN",
            "DATETIME": "TIMESTAMP",
            "JSONB": "JSON",
        }
        return aliases.get(normalized, normalized)

    def column_definition(self, col_name, data_type, nullable, is_primary_key=False):
        original = (data_type or "VARCHAR").upper().strip()
        if original.startswith(("ENUM", "SET")) or original in {"TINYTEXT", "MEDIUMTEXT", "LONGTEXT"}:
            data_type = "VARCHAR"
        elif original in {"TINYBLOB", "MEDIUMBLOB", "LONGBLOB", "BINARY", "VARBINARY"}:
            data_type = "BLOB"
        # Generated BIT seed values are textual binary samples, while DuckDB's
        # BIT type accepts only 0/1 bit strings. Preserve the generated values.
        elif original.startswith("BIT("): data_type = "VARCHAR"
        elif original.startswith("FLOAT("): data_type = "FLOAT"
        elif original.startswith("DOUBLE("): data_type = "DOUBLE"
        elif original == "MEDIUMINT" or original.startswith("MEDIUMINT("): data_type = "INTEGER"
        elif original == "TINYINT" or original.startswith("TINYINT("): data_type = "TINYINT"
        elif original.startswith("SMALLINT("): data_type = "SMALLINT"
        elif original.startswith("INT(") or original.startswith("INTEGER("): data_type = "INTEGER"
        elif original.startswith("BIGINT("): data_type = "BIGINT"
        elif original == "DATETIME": data_type = "TIMESTAMP"
        elif original.startswith("JSON"): data_type = "JSON"
        # The schema builder emits the table-level PRIMARY KEY constraint.
        return f"{col_name} {data_type}{'' if nullable else ' NOT NULL'}"

    def create_index_sql(self, table_name, index_name, columns, is_unique=False):
        columns = [re.sub(r"^([^()]+)\(\d+\)$", r"\1", str(c).strip()) for c in columns]
        return f"CREATE {'UNIQUE ' if is_unique else ''}INDEX {index_name} ON {table_name} ({', '.join(columns)});"

    def render_arithmetic(self, node):
        if str(node.operator).upper() == "DIV" and len(node.children) == 2:
            left, right = (self.render_node(child) for child in node.children)
            return f"TRUNC(({left})::DOUBLE / NULLIF(({right})::DOUBLE, 0))"
        return super().render_arithmetic(node)

    def render_function_call(self, node):
        sql = super().render_function_call(node)
        filter_where = node.meta.get("filter_where")
        if filter_where is not None:
            clause = f"FILTER (WHERE {self._strip_clause_parentheses(self.render_node(filter_where))})"
            if " OVER " in sql:
                function_sql, window_sql = sql.split(" OVER ", 1)
                return f"{function_sql} {clause} OVER {window_sql}"
            return f"{sql} {clause}"
        return sql

    def render_parsed_select(self, node):
        distinct_on = node.meta.get("distinct_on", [])
        if not distinct_on: return super().render_parsed_select(node)
        original = node.distinct; node.distinct = False
        try: sql = super().render_parsed_select(node)
        finally: node.distinct = original
        prefix = "DISTINCT ON (" + ", ".join(self.render_node(x) for x in distinct_on) + ") "
        return sql.replace("SELECT ", "SELECT " + prefix, 1)

    def render_comparison_operator(self, operator: str) -> str:
        return {"REGEXP": "SIMILAR TO", "RLIKE": "SIMILAR TO", "NOT REGEXP": "NOT SIMILAR TO", "NOT RLIKE": "NOT SIMILAR TO"}.get(operator, operator)

    def literal(self, value: Any, data_type: Optional[str]) -> str:
        if value is None: return "NULL"
        if (data_type or "").upper() in {"BOOLEAN", "BOOL"}: return str(value).upper()
        return super().literal(value, data_type)
