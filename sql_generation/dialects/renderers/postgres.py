"""PostgreSQL SQL renderer."""

from __future__ import annotations

import re
from typing import Any, Optional

from .base import DialectRenderer
from ..text_policy import resolve_postgresql_text_policy


class PostgreSQLRenderer(DialectRenderer):
    name = "POSTGRESQL"
    identifier_quote = '"'

    def render_lateral_relation(self, sql: str) -> str:
        return "LATERAL " + sql

    def render_table_function(self, node) -> str:
        return self._render_table_function_sql(node)

    def render_arithmetic(self, node) -> str:
        if (
            node.operator == "%"
            and len(node.children) == 2
            and not node.metadata.get("parsed_sql")
        ):
            left = self.render_node(node.children[0])
            right = self.render_node(node.children[1])
            return (
                "((" + left + ")::numeric % "
                "NULLIF((" + right + ")::numeric, 0))"
            )
        if str(node.operator).upper() == "DIV" and len(node.children) == 2:
            left = self.render_node(node.children[0])
            right = self.render_node(node.children[1])
            return (
                "TRUNC((" + left + ")::numeric / "
                "NULLIF((" + right + ")::numeric, 0))"
            )
        return super().render_arithmetic(node)

    def create_database_sql(self, db_name: str) -> str:
        policy = resolve_postgresql_text_policy(getattr(self, "db_config", None))
        if policy.configured:
            return f"CREATE DATABASE {db_name} ENCODING '{policy.encoding}' TEMPLATE template0;"
        return f"CREATE DATABASE {db_name};"

    def session_settings_sql(self) -> str:
        return resolve_postgresql_text_policy(
            getattr(self, "db_config", None)
        ).setup_sql

    def use_database_sql(self, db_name: str) -> str:
        return ""

    def drop_database_sql(self, db_name: str) -> str:
        terminate_sql = (
            "SELECT pg_terminate_backend(pid) "
            f"FROM pg_stat_activity WHERE datname = '{db_name}';"
        )
        return f"{terminate_sql}\nDROP DATABASE IF EXISTS {db_name};"

    def column_definition(
        self,
        col_name: str,
        data_type: str,
        nullable: bool,
        is_primary_key: bool = False,
    ) -> str:
        original = (data_type or "").upper().strip()
        # Normalize common MariaDB/MySQL types before emitting PostgreSQL DDL.
        # Keep this mapping here (rather than mutating Table metadata), so the
        # source dialect can still render the same schema unchanged.
        if original.startswith(("ENUM", "SET")):
            data_type = "TEXT"
        elif original in {"TINYTEXT", "MEDIUMTEXT", "LONGTEXT"}:
            data_type = "TEXT"
        elif original in {"BLOB", "TINYBLOB", "MEDIUMBLOB", "LONGBLOB", "BINARY", "VARBINARY"}:
            data_type = "BYTEA"
        elif original.startswith("BIT("):
            data_type = original
        elif original.startswith("FLOAT("):
            data_type = "NUMERIC" + original[len("FLOAT"):]
        elif original.startswith("DOUBLE("):
            data_type = "NUMERIC" + original[len("DOUBLE"):]
        elif original == "DOUBLE":
            data_type = "DOUBLE PRECISION"
        elif original == "MEDIUMINT" or original.startswith("MEDIUMINT("):
            data_type = "INTEGER"
        elif original == "TINYINT" or original.startswith("TINYINT("):
            data_type = "SMALLINT"
        elif original == "YEAR":
            data_type = "SMALLINT"
        elif original == "DATETIME":
            data_type = "TIMESTAMP"
        elif original.startswith("JSON"):
            data_type = "JSONB"

        if is_primary_key and "INT" in original:
            return f"{col_name} SERIAL PRIMARY KEY"
        nullable_str = "NULL" if nullable else "NOT NULL"
        collation = ""
        policy = resolve_postgresql_text_policy(getattr(self, "db_config", None))
        if policy.collation and self._is_text_type(data_type):
            collation = f" {policy.collation_sql}"
        return f"{col_name} {data_type}{collation} {nullable_str}"

    def function_name(self, function_name: str) -> str:
        return function_name

    @staticmethod
    def normalize_cast_type(target_type: str) -> str:
        normalized = " ".join(str(target_type or "").upper().split())
        base = normalized.split("(", 1)[0].strip()
        aliases = {
            "SIGNED": "BIGINT",
            "UNSIGNED": "NUMERIC",
            "CHAR": "TEXT",
            "CHARACTER": "TEXT",
            "STRING": "TEXT",
            "TINYTEXT": "TEXT",
            "MEDIUMTEXT": "TEXT",
            "LONGTEXT": "TEXT",
            "DATETIME": "TIMESTAMP",
            "DOUBLE": "DOUBLE PRECISION",
            "BINARY": "BYTEA",
            "VARBINARY": "BYTEA",
            "TINYBLOB": "BYTEA",
            "BLOB": "BYTEA",
            "MEDIUMBLOB": "BYTEA",
            "LONGBLOB": "BYTEA",
            "TINYINT": "SMALLINT",
            "MEDIUMINT": "INTEGER",
            "YEAR": "SMALLINT",
            "JSON": "JSONB",
        }
        if base in {"ENUM", "SET"}:
            return "TEXT"
        if base == "CHAR" and normalized != "CHAR":
            return "VARCHAR" + normalized[len("CHAR"):]
        if base in {"BINARY", "VARBINARY"}:
            return "BYTEA"
        if base in {"FLOAT", "DOUBLE"} and "(" in normalized:
            return "NUMERIC" + normalized[normalized.index("("):]
        return aliases.get(normalized, normalized)

    def render_function_call(self, node) -> str:
        sql = super().render_function_call(node)
        filter_where = node.meta.get("filter_where")
        if filter_where is not None:
            filter_sql = f"FILTER (WHERE {self._strip_clause_parentheses(self.render_node(filter_where))})"
            if " OVER " in sql:
                function_sql, window_sql = sql.split(" OVER ", 1)
                return f"{function_sql} {filter_sql} OVER {window_sql}"
            return f"{sql} {filter_sql}"
        return sql

    def render_parsed_select(self, node) -> str:
        distinct_on = node.meta.get("distinct_on", [])
        if not distinct_on:
            return super().render_parsed_select(node)
        original_distinct = node.distinct
        node.distinct = False
        try:
            sql = super().render_parsed_select(node)
        finally:
            node.distinct = original_distinct
        prefix = "DISTINCT ON (" + ", ".join(self.render_node(item) for item in distinct_on) + ") "
        return sql.replace("SELECT ", "SELECT " + prefix, 1)

    def render_comparison_operator(self, operator: str) -> str:
        if operator in {"REGEXP", "RLIKE"}:
            return "~"
        if operator in {"NOT REGEXP", "NOT RLIKE"}:
            return "!~"
        if operator == "IREGEXP":
            return "~*"
        if operator == "NOT IREGEXP":
            return "!~*"
        return operator

    def literal(self, value: Any, data_type: Optional[str]) -> str:
        if value is None:
            return "NULL"
        data_type = (data_type or "UNKNOWN").upper()
        if data_type in {"BOOLEAN", "BOOL"}:
            return str(value).upper()
        return super().literal(value, data_type)

    @staticmethod
    def _is_text_type(data_type: str | None) -> bool:
        normalized = str(data_type or "").upper().strip()
        base = normalized.split("(", 1)[0].split()[0]
        return base in {
            "CHAR", "CHARACTER", "VARCHAR", "TEXT", "TINYTEXT",
            "MEDIUMTEXT", "LONGTEXT", "STRING", "ENUM", "SET",
        }

    def create_index_sql(
        self,
        table_name: str,
        index_name: str,
        columns,
        is_unique: bool = False,
    ) -> str:
        unique_clause = "UNIQUE" if is_unique else ""
        # MySQL prefix indexes use ``column(length)``. PostgreSQL has no
        # equivalent syntax for ordinary indexes; index the complete value.
        normalized_columns = [
            re.sub(r"^([^()]+)\(\d+\)$", r"\1", str(column).strip())
            for column in columns
        ]
        columns_str = ", ".join(normalized_columns)
        return f"CREATE {unique_clause} INDEX {index_name} ON {table_name} ({columns_str});"
