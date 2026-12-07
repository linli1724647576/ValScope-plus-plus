"""MariaDB SQL renderer."""

from __future__ import annotations

from typing import Any, Optional

from .base import DialectRenderer
from .mysql_text import MySQLTextPolicyRendererMixin


class MariaDBRenderer(MySQLTextPolicyRendererMixin, DialectRenderer):
    name = "MARIADB"

    def drop_database_sql(self, db_name: str) -> str:
        return f"DROP DATABASE IF EXISTS {db_name};"

    def column_definition(
        self,
        col_name: str,
        data_type: str,
        nullable: bool,
        is_primary_key: bool = False,
    ) -> str:
        if data_type.upper() == "JSON":
            data_type = "LONGTEXT"
        nullable_str = "NULL" if nullable else "NOT NULL"
        if is_primary_key and "INT" in data_type.upper():
            return f"{col_name} {data_type} {nullable_str} AUTO_INCREMENT"
        return f"{col_name} {data_type} {nullable_str}"

    def function_name(self, function_name: str) -> str:
        function_mapping = {
            "TO_CHAR": "DATE_FORMAT",
            "VARIANCE_POP": "VAR_POP",
            "VARIANCE_SAMP": "VAR_SAMP",
        }
        return function_mapping.get(function_name, function_name)

    def literal(self, value: Any, data_type: Optional[str]) -> str:
        data_type = (data_type or "UNKNOWN").upper()
        if value is None:
            return "NULL"
        if data_type == "JSON":
            value_str = str(value)
            safe_value = "".join(char for char in value_str if ord(char) < 128)
            return f'"{safe_value.replace(chr(34), chr(92) + chr(34))}"'
        if data_type in {"BOOLEAN", "BOOL"}:
            value_str = str(value).lower()
            if value_str in {"true", "false"}:
                return "1" if value_str == "true" else "0"
        if data_type in {"GEOMETRY", "POINT", "LINESTRING", "POLYGON"}:
            return "NULL"
        if data_type in {"BLOB", "TINYBLOB", "MEDIUMBLOB", "LONGBLOB"}:
            value_str = str(value)
            if value_str.startswith("X'") and value_str.endswith("'"):
                hex_part = value_str[2:-1]
                if len(hex_part) % 2 != 0:
                    hex_part = "0" + hex_part
                if all(char in "0123456789ABCDEFabcdef" for char in hex_part):
                    return f"CONVERT(X'{hex_part}' USING utf8mb4)"
            return "X''"
        return super().literal(value, data_type)

    def create_index_sql(
        self,
        table_name: str,
        index_name: str,
        columns,
        is_unique: bool = False,
    ) -> str:
        unique_clause = "UNIQUE" if is_unique else ""
        columns_str = ", ".join(columns)
        return f"CREATE {unique_clause} INDEX {index_name} ON {table_name} ({columns_str});"

    def session_settings_sql(self) -> str:
        return (
            "SET GLOBAL sort_buffer_size = 64 * 1024 * 1024;\n"
            "SET GLOBAL read_rnd_buffer_size = 8 * 1024 * 1024;"
        )
