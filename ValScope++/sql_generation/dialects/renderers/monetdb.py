"""MonetDB SQL renderer."""

from __future__ import annotations

import re
from typing import Any, Optional

from .base import DialectRenderer


class MonetDBRenderer(DialectRenderer):
    name = "MONETDB"

    def bit_literal(self, value: int, bit_count: int) -> str:
        return str(int(value))
    identifier_quote = '"'

    def render_create_table(self, node) -> str:
        """Keep MonetDB temporary CTAS rows visible after a commit.

        MonetDB's default temporary-table behavior is ``ON COMMIT DELETE
        ROWS``.  The oracle executes a materialization CTAS and then reads the
        temporary relation from a subsequent statement, so the default would
        make every materialized relation appear empty when the connection is
        in autocommit mode.  The Oracle stage also uses a transaction for
        MonetDB, but keep this clause explicit so the generated SQL remains
        correct if the connection policy changes.
        """
        rendered = super().render_create_table(node)
        if node.temporary:
            return f"{rendered} ON COMMIT PRESERVE ROWS"
        return rendered

    def create_database_sql(self, db_name: str) -> str:
        # MonetDB databases are created outside SQL and selected at connection
        # time.  The pipeline's per-round database name is therefore mapped to
        # the connected database's default schema.
        return ""

    def use_database_sql(self, db_name: str) -> str:
        return "SET SCHEMA root;"

    def drop_database_sql(self, db_name: str) -> str:
        # Current grammar schemas use t1/t2/t3.  Dropping these keeps repeated
        # rounds executable while using MonetDB's fixed connection database.
        return (
            "SET SCHEMA root;\n"
            "DROP TABLE IF EXISTS t3;\n"
            "DROP TABLE IF EXISTS t2;\n"
            "DROP TABLE IF EXISTS t1;"
        )

    def column_definition(
        self,
        col_name: str,
        data_type: str,
        nullable: bool,
        is_primary_key: bool = False,
    ) -> str:
        original = (data_type or "").upper().strip()
        normalized = original
        if normalized.startswith(("ENUM", "SET")):
            normalized = "TEXT"
        elif normalized in {"TINYTEXT", "MEDIUMTEXT", "LONGTEXT"}:
            normalized = "TEXT"
        elif normalized in {"TINYBLOB", "MEDIUMBLOB", "LONGBLOB"}:
            normalized = "BLOB"
        elif normalized.startswith("TINYINT("):
            normalized = "TINYINT"
        elif normalized.startswith("BIT"):
            normalized = "SMALLINT"
        elif normalized == "YEAR":
            normalized = "SMALLINT"
        elif normalized == "DATETIME":
            normalized = "TIMESTAMP"
        elif normalized.startswith("DOUBLE("):
            normalized = "DOUBLE"
        elif normalized in {"GEOMETRY", "POINT", "LINESTRING", "POLYGON"}:
            normalized = "TEXT"

        nullable_str = "NULL" if nullable else "NOT NULL"
        return f"{col_name} {normalized} {nullable_str}"

    def render_comparison_operator(self, operator: str) -> str:
        if operator in {"REGEXP", "RLIKE"}:
            return "LIKE"
        if operator in {"NOT REGEXP", "NOT RLIKE", "IREGEXP", "NOT IREGEXP"}:
            return "NOT LIKE"
        return operator

    def render_function_call(self, node) -> str:
        if node.function.name == "GROUP_CONCAT" and node.children:
            args = [self.render_node(child) for child in node.children]
            return f"GROUP_CONCAT({', '.join(args)})"
        return super().render_function_call(node)

    def render_arithmetic(self, node) -> str:
        if str(node.operator).upper() == "DIV" and len(node.children) == 2:
            left = self.render_node(node.children[0])
            right = self.render_node(node.children[1])
            return f"CAST(({left}) / NULLIF(({right}), 0) AS BIGINT)"
        return super().render_arithmetic(node)

    def literal(self, value: Any, data_type: Optional[str]) -> str:
        if value is None:
            return "NULL"
        data_type = (data_type or "UNKNOWN").upper()
        value_str = str(value)
        if data_type in {"BOOLEAN", "BOOL"}:
            return "TRUE" if value_str.lower() == "true" else "FALSE"
        if data_type.startswith("BIT"):
            bit_match = re.fullmatch(r"[bB]'([01]+)'", value_str)
            if bit_match:
                return str(int(bit_match.group(1), 2))
            return "0"
        if data_type in {"BLOB", "TINYBLOB", "MEDIUMBLOB", "LONGBLOB"}:
            if value_str.startswith("X'") and value_str.endswith("'"):
                return value_str
            return "NULL"
        if data_type in {"GEOMETRY", "POINT", "LINESTRING", "POLYGON"}:
            return "NULL"
        return super().literal(value, data_type)

    def create_index_sql(
        self,
        table_name: str,
        index_name: str,
        columns,
        is_unique: bool = False,
    ) -> str:
        unique_clause = "UNIQUE " if is_unique else ""
        normalized_columns = [
            re.sub(r"^([^()]+)\(\d+\)$", r"\1", str(column).strip())
            for column in columns
        ]
        columns_str = ", ".join(normalized_columns)
        return f"CREATE {unique_clause}INDEX {index_name} ON {table_name} ({columns_str});"
