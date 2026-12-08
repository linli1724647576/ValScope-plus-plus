"""CrateDB SQL renderer."""

import re

from .base import DialectRenderer


class CrateDBRenderer(DialectRenderer):
    name = "CRATEDB"
    identifier_quote = '"'

    @staticmethod
    def _normalized_type_parts(data_type):
        normalized = " ".join(str(data_type or "").upper().strip().split())
        base = normalized.split("(", 1)[0].strip()
        suffix = normalized[len(base):]
        return normalized, base, suffix

    @classmethod
    def normalize_storage_type(cls, data_type):
        normalized, base, suffix = cls._normalized_type_parts(data_type)
        integer_base = base.removesuffix(" UNSIGNED").removesuffix(" SIGNED")

        if base == "UNSIGNED" or normalized.endswith(" UNSIGNED"):
            return "NUMERIC"
        if integer_base in {"TINYINT", "SMALLINT", "MEDIUMINT", "INT", "INTEGER", "YEAR"}:
            return "INTEGER"
        if integer_base == "BIGINT" or base == "SIGNED":
            return "BIGINT"
        if base == "BIT":
            return "INTEGER"
        if base in {"FLOAT", "REAL"}:
            return "FLOAT"
        if base in {"DOUBLE", "DOUBLE PRECISION"}:
            return "DOUBLE PRECISION"
        if base in {"DECIMAL", "NUMERIC"}:
            return "NUMERIC" + suffix
        if base in {"BOOL", "BOOLEAN"}:
            return "BOOLEAN"
        if base in {"DATE", "DATETIME", "TIMESTAMP"}:
            return "TIMESTAMP"
        if base in {
            "CHAR", "CHARACTER", "VARCHAR", "NCHAR", "NVARCHAR", "STRING",
            "TEXT", "TINYTEXT", "MEDIUMTEXT", "LONGTEXT", "ENUM", "SET",
            "BINARY", "VARBINARY", "BYTEA", "BLOB", "TINYBLOB",
            "MEDIUMBLOB", "LONGBLOB", "JSON", "JSONB", "TIME",
        }:
            return "TEXT"
        return normalized or data_type

    @classmethod
    def normalize_cast_type(cls, data_type):
        normalized, base, _ = cls._normalized_type_parts(data_type)
        if base == "DATE":
            # DATE is a supported cast with truncation semantics in CrateDB.
            return "DATE"
        return cls.normalize_storage_type(normalized)

    @staticmethod
    def category_for_type(data_type, fallback=None):
        normalized = " ".join(str(data_type or "").upper().split())
        base = normalized.split("(", 1)[0].strip()
        if base in {"BYTE", "SHORT", "INTEGER", "BIGINT", "LONG", "FLOAT", "REAL", "DOUBLE", "DOUBLE PRECISION", "NUMERIC", "DECIMAL"}:
            return "numeric"
        if base in {"TEXT", "STRING", "VARCHAR", "CHAR", "CHARACTER"}:
            return "string"
        if base in {"DATE", "TIMESTAMP", "TIMESTAMP WITH TIME ZONE", "TIMESTAMP WITHOUT TIME ZONE"}:
            return "datetime"
        if base in {"BOOLEAN", "BOOL"}:
            return "boolean"
        return fallback

    def render_node(self, node):
        depth = getattr(self, "_crate_render_depth", 0)
        self._crate_render_depth = depth + 1
        try:
            sql = super().render_node(node)
        finally:
            self._crate_render_depth = depth
        if depth == 0 and sql and self._has_full_outer_parentheses(sql):
            sql = sql[1:-1].strip()
        return sql

    def create_database_sql(self, db_name: str) -> str:
        # CrateDB has a single catalog (normally ``doc``), so map the
        # runner's per-round database name to an isolated schema.
        schema = self.quote_identifier(db_name)
        return f"CREATE SCHEMA IF NOT EXISTS {schema};"

    def use_database_sql(self, db_name: str) -> str:
        return f"SET search_path TO {self.quote_identifier(db_name)};"

    def drop_database_sql(self, db_name: str) -> str:
        return f"DROP SCHEMA IF EXISTS {self.quote_identifier(db_name)} CASCADE;"

    def column_definition(self, col_name, data_type, nullable, is_primary_key=False):
        mapped = self.normalize_storage_type(data_type)
        return super().column_definition(col_name, mapped, nullable, is_primary_key)

    def create_index_sql(self, table_name, index_name, columns, is_unique=False):
        # CrateDB manages indexing internally and rejects CREATE INDEX.
        return ""

    def insert_values_sql(self, table_name, columns, rows):
        normalized_rows = []
        for row in rows:
            values = []
            for value in row:
                text = str(value)
                match = re.fullmatch(r"[xX]'([0-9A-Fa-f]*)'", text)
                if match:
                    text = f"'{match.group(1)}'"
                else:
                    match = re.fullmatch(r"[bB]'([01]+)'", text)
                    if match:
                        text = str(int(match.group(1), 2))
                values.append(text)
            normalized_rows.append(values)
        return super().insert_values_sql(table_name, columns, normalized_rows)

    def literal(self, value, data_type):
        if value is None:
            return "NULL"
        normalized = str(data_type or "").upper()
        base = normalized.split("(", 1)[0].split()[0]
        if base == "BIT":
            text = str(value).strip().strip("'")
            if text.startswith("b'") and text.endswith("'"):
                text = text[2:-1]
            try:
                return str(int(text, 2))
            except ValueError:
                return "0"
        if base in {"BLOB", "TINYBLOB", "MEDIUMBLOB", "LONGBLOB"}:
            text = str(value).strip()
            if text.upper().startswith("X'") and text.endswith("'"):
                text = text[2:-1]
            return "'" + text.replace("'", "''") + "'"
        return super().literal(value, data_type)

    def render_set_operation(self, node) -> str:
        # Never edit rendered SQL text around UNION: a closing parenthesis may
        # belong to WHERE rather than the operand. Render operands explicitly.
        query_sqls = [(self.render_node(query) or "").strip() for query in node.queries]
        query_sqls = [sql[1:-1] if self._has_full_outer_parentheses(sql) else sql for sql in query_sqls if sql]
        if len(query_sqls) < 2:
            return ""
        operations = list(node.operations[: len(query_sqls) - 1])
        operations.extend([node.operation_type] * (len(query_sqls) - 1 - len(operations)))
        parts = [query_sqls[0]]
        for operation, sql in zip(operations, query_sqls[1:]):
            parts.extend([self.render_set_operation_operator(operation), sql])
        return " ".join(parts)

    def render_join_node(self, node) -> str:
        if str(getattr(node, "kind", "")).upper().startswith("CROSS"):
            condition = node.condition
            node.condition = None
            try:
                return super().render_join_node(node)
            finally:
                node.condition = condition
        return super().render_join_node(node)

    def render_comparison_operator(self, operator: str) -> str:
        return {
            "REGEXP": "~", "RLIKE": "~", "NOT REGEXP": "!~",
            "NOT RLIKE": "!~", "IREGEXP": "~*", "NOT IREGEXP": "!~*",
        }.get(operator.upper(), operator)
