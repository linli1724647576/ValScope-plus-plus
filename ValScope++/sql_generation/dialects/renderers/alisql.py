"""AliSQL SQL renderer."""

from __future__ import annotations

from typing import Any, Optional

from .base import DialectRenderer
from .mysql_text import MySQLTextPolicyRendererMixin


class AliSQLRenderer(MySQLTextPolicyRendererMixin, DialectRenderer):
    name = "ALISQL"

    def render_lateral_relation(self, sql: str) -> str:
        return f"LATERAL {sql}"

    def drop_database_sql(self, db_name: str) -> str:
        return f"DROP DATABASE IF EXISTS {db_name};"

    def column_definition(self, col_name, data_type, nullable, is_primary_key=False):
        nullable_str = "NULL" if nullable else "NOT NULL"
        if is_primary_key and "INT" in data_type.upper():
            return f"{col_name} {data_type} {nullable_str} AUTO_INCREMENT"
        return f"{col_name} {data_type} {nullable_str}"

    def function_name(self, function_name: str) -> str:
        return {
            "TO_CHAR": "DATE_FORMAT",
            "VARIANCE_POP": "VAR_POP",
            "VARIANCE_SAMP": "VAR_SAMP",
        }.get(function_name, function_name)

    def literal(self, value: Any, data_type: Optional[str]) -> str:
        if value is None:
            return "NULL"
        kind = (data_type or "UNKNOWN").upper()
        value_str = str(value)
        if kind in {"BOOLEAN", "BOOL"}:
            return f"'{value_str.lower()}'"
        if kind in {"BLOB", "TINYBLOB", "MEDIUMBLOB", "LONGBLOB"}:
            if value_str.startswith("X'") and value_str.endswith("'"):
                hex_part = value_str[2:-1]
                if len(hex_part) % 2:
                    hex_part = "0" + hex_part
                if all(c in "0123456789ABCDEFabcdef" for c in hex_part):
                    return f"CONVERT(X'{hex_part}' USING utf8mb4)"
            return "X''"
        return super().literal(value, data_type)

    def create_index_sql(self, table_name, index_name, columns, is_unique=False):
        unique_clause = "UNIQUE" if is_unique else ""
        return f"CREATE {unique_clause} INDEX {index_name} ON {table_name} ({', '.join(columns)});"

    def session_settings_sql(self) -> str:
        return (
            "SET GLOBAL sort_buffer_size = 64 * 1024 * 1024;\n"
            "SET GLOBAL read_rnd_buffer_size = 8 * 1024 * 1024;"
        )
