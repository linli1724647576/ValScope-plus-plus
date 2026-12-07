"""Vitess SQL renderer."""

from __future__ import annotations

from typing import Any, Optional

from .base import DialectRenderer
from .mysql_text import MySQLTextPolicyRendererMixin


class VitessRenderer(MySQLTextPolicyRendererMixin, DialectRenderer):
    name = "VITESS"

    def drop_database_sql(self, db_name: str) -> str:
        return f"DROP DATABASE IF EXISTS {db_name};"

    def use_database_sql(self, db_name: str) -> str:
        return f"USE {db_name};"

    def column_definition(self, col_name, data_type, nullable, is_primary_key=False):
        nullable_sql = "NULL" if nullable else "NOT NULL"
        if is_primary_key and "INT" in data_type.upper():
            return f"{col_name} {data_type} {nullable_sql} AUTO_INCREMENT"
        return f"{col_name} {data_type} {nullable_sql}"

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
                if all(char in "0123456789ABCDEFabcdef" for char in hex_part):
                    return f"CONVERT(X'{hex_part}' USING utf8mb4)"
            return "X''"
        return super().literal(value, data_type)

    def create_index_sql(self, table_name, index_name, columns, is_unique=False):
        unique_sql = "UNIQUE " if is_unique else ""
        return f"CREATE {unique_sql}INDEX {index_name} ON {table_name} ({', '.join(columns)});"

    def session_settings_sql(self) -> str:
        return ""
