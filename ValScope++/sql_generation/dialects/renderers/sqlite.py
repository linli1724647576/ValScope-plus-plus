"""Independent SQLite SQL renderer."""

import re
from typing import Any, Optional

from .base import DialectRenderer
from ..text_policy import parse_case_sensitive


class SQLiteRenderer(DialectRenderer):
    name = "SQLITE"
    identifier_quote = '"'

    def explain_sql(self, statement: str) -> str:
        return f"EXPLAIN QUERY PLAN {statement}"

    def create_database_sql(self, db_name: str) -> str:
        return ""

    def use_database_sql(self, db_name: str) -> str:
        return ""

    def drop_database_sql(self, db_name: str) -> str:
        return ""

    def session_settings_sql(self) -> str:
        return "PRAGMA foreign_keys = ON;"

    def bit_literal(self, value: int, bit_count: int) -> str:
        return str(int(value))

    def column_definition(self, col_name, data_type, nullable, is_primary_key=False):
        original = (data_type or "TEXT").upper().strip()
        if original.startswith(("ENUM", "SET")) or "TEXT" in original or "CHAR" in original:
            data_type = "TEXT"
        elif "BLOB" in original or original.startswith(("BINARY", "VARBINARY", "BIT(")):
            data_type = "BLOB"
        elif original.startswith(("TINYINT", "SMALLINT", "MEDIUMINT", "INT", "BIGINT", "YEAR")):
            data_type = "INTEGER"
        elif original.startswith(("FLOAT", "DOUBLE", "REAL")):
            data_type = "REAL"
        elif original.startswith(("DECIMAL", "NUMERIC")):
            data_type = "NUMERIC"
        elif original.startswith(("DATE", "TIME", "DATETIME", "TIMESTAMP")):
            data_type = "TEXT"
        elif original.startswith("JSON"):
            data_type = "TEXT"
        collation = ""
        config = getattr(self, "db_config", {}) or {}
        if "case_sensitive" in config and data_type == "TEXT":
            collation_name = "BINARY" if parse_case_sensitive(config) else "NOCASE"
            collation = f" COLLATE {collation_name}"
        return f"{col_name} {data_type}{collation}{'' if nullable else ' NOT NULL'}"

    def create_index_sql(self, table_name, index_name, columns, is_unique=False):
        columns = [re.sub(r"^([^()]+)\(\d+\)$", r"\1", str(c).strip()) for c in columns]
        return f"CREATE {'UNIQUE ' if is_unique else ''}INDEX {index_name} ON {table_name} ({', '.join(columns)});"

    def render_arithmetic(self, node):
        if str(node.operator).upper() == "DIV" and len(node.children) == 2:
            left, right = (self.render_node(child) for child in node.children)
            return f"CAST(({left}) / NULLIF(({right}), 0) AS INTEGER)"
        return super().render_arithmetic(node)

    def render_logical(self, node) -> str:
        if str(node.operator).upper() != "NOT":
            return super().render_logical(node)
        if not node.children:
            return "NOT"

        # SQLite gives NOT lower precedence than arithmetic and comparison.
        # Keep the complete unary expression atomic when it is nested inside
        # another expression, for example ``(NOT (x + 1)) < y``.
        return f"(NOT {self.render_node(node.children[0])})"

    def render_comparison_operator(self, operator: str) -> str:
        return {
            "RLIKE": "REGEXP",
            "NOT RLIKE": "NOT REGEXP",
        }.get(operator, operator)

    def render_set_operation_operator(self, operation: str) -> str:
        normalized = " ".join(str(operation).upper().split())
        return {
            "UNION DISTINCT": "UNION",
            "INTERSECT ALL": "INTERSECT",
            "INTERSECT DISTINCT": "INTERSECT",
            "EXCEPT ALL": "EXCEPT",
            "EXCEPT DISTINCT": "EXCEPT",
        }.get(normalized, normalized)

    @staticmethod
    def _set_operand_requires_parentheses(query) -> bool:
        # SQLite rejects parenthesized compound SELECT operands. Flatten them
        # even when doing so changes the grouping of mixed set operations.
        return False

    def literal(self, value: Any, data_type: Optional[str]) -> str:
        if value is None:
            return "NULL"
        if (data_type or "").upper() in {"BOOLEAN", "BOOL"}:
            return "1" if bool(value) else "0"
        return super().literal(value, data_type)
