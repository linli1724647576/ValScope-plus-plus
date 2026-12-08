"""Virtuoso SQL renderer."""

from __future__ import annotations

import re

from .base import DialectRenderer


class VirtuosoRenderer(DialectRenderer):
    name = "VIRTUOSO"
    identifier_quote = '"'

    def explain_sql(self, statement: str) -> str:
        escaped_statement = statement.replace("'", "''")
        return f"EXPLAIN ('{escaped_statement}')"

    def create_database_sql(self, db_name: str) -> str:
        return ""

    def use_database_sql(self, db_name: str) -> str:
        return ""

    def drop_database_sql(self, db_name: str) -> str:
        return "\n".join(f"DROP TABLE {name} IF EXISTS;" for name in ("t3", "t2", "t1"))

    def column_definition(self, col_name, data_type, nullable, is_primary_key=False):
        normalized = (data_type or "VARCHAR").upper().strip()
        if normalized.startswith(("ENUM", "SET")) or normalized in {
            "TEXT", "TINYTEXT", "MEDIUMTEXT", "LONGTEXT", "JSON",
        }:
            normalized = "VARCHAR(4000)"
        elif normalized in {"BLOB", "TINYBLOB", "MEDIUMBLOB", "LONGBLOB"}:
            normalized = "VARBINARY(4000)"
        elif normalized.startswith("TINYINT") or normalized == "BOOLEAN":
            normalized = "SMALLINT"
        elif normalized.startswith("BIT"):
            normalized = "INTEGER"
        elif normalized == "MEDIUMINT":
            normalized = "INTEGER"
        elif re.fullmatch(r"FLOAT\s*\([^)]*\)", normalized):
            normalized = "FLOAT"
        elif normalized == "TIMESTAMP":
            normalized = "DATETIME"
        elif normalized.startswith("DOUBLE"):
            normalized = "DOUBLE PRECISION"
        elif normalized in {"GEOMETRY", "POINT", "LINESTRING", "POLYGON"}:
            normalized = "VARCHAR(4000)"
        return f"{col_name} {normalized} {'NULL' if nullable else 'NOT NULL'}"

    def render_arithmetic(self, node) -> str:
        if node.operator == "%" and len(node.children) >= 2:
            left = self.render_node(node.children[0])
            right = self.render_node(node.children[1])
            if node.metadata.get("parsed_sql"):
                return f"MOD({left}, {right})"
            return f"MOD({left}, NULLIF({right}, 0))"
        return super().render_arithmetic(node)

    def _render_value_expression(self, node) -> str:
        sql = self.render_node(node)
        if type(node).__name__ in {"ComparisonNode", "LogicalNode"}:
            return f"CASE WHEN {sql} THEN 1 ELSE 0 END"
        return sql

    def render_group_by(self, node) -> str:
        if not node.expressions:
            return ""
        return ", ".join(self._render_value_expression(expr) for expr in node.expressions)

    def render_set_operation(self, node) -> str:
        if not node.queries or len(node.queries) < 2:
            return ""
        query_sqls = []
        for index, query in enumerate(node.queries):
            sql = self.render_node(query).strip()
            if not sql:
                continue
            if index > 0 and ("ORDER BY" in sql.upper() or " TOP " in f" {sql.upper()} "):
                if not (sql.startswith("(") and sql.endswith(")")):
                    sql = f"({sql})"
            query_sqls.append(sql)
        if len(query_sqls) < 2:
            return ""
        operations = node.operations[: len(query_sqls) - 1]
        if len(operations) < len(query_sqls) - 1:
            operations.extend([node.operation_type] * (len(query_sqls) - 1 - len(operations)))
        parts = [query_sqls[0]]
        for operation, sql in zip(operations, query_sqls[1:]):
            parts.extend([operation.upper(), sql])
        return " ".join(parts)

    def insert_values_sql(self, table_name, columns, rows):
        column_sql = ", ".join(columns)
        return "\n".join(
            f"INSERT INTO {table_name} ({column_sql}) VALUES ({', '.join(row)});"
            for row in rows
        )

    def create_index_sql(self, table_name, index_name, columns, is_unique=False):
        columns = [re.sub(r"^([^()]+)\(\d+\)$", r"\1", str(c).strip()) for c in columns]
        return f"CREATE {'UNIQUE ' if is_unique else ''}INDEX {index_name} ON {table_name} ({', '.join(columns)});"

    def bit_literal(self, value: int, bit_count: int) -> str:
        return str(int(value))

    def render_literal_node(self, node) -> str:
        data_type = str(node.data_type or "").upper()
        value = str(node.value).upper()
        if data_type in {"BOOLEAN", "BOOL", "WORD"} and value in {"TRUE", "FALSE"}:
            return "(1 = 1)" if value == "TRUE" else "(1 = 0)"
        rendered = super().render_literal_node(node)
        # Keep typed temporal literals typed.  Virtuoso does not reliably
        # coerce VARCHAR arguments supplied to DATEADD/DATEDIFF and date-part
        # functions, which otherwise turns valid generated expressions into
        # DT001/DT006 errors.
        temporal_type = {
            "DATE": "DATE",
            "DATETIME": "DATETIME",
            "TIMESTAMP": "DATETIME",
            "TIME": "TIME",
        }.get(data_type)
        if temporal_type and rendered != "NULL":
            return f"CAST({rendered} AS {temporal_type})"
        return rendered

    def render_comparison(self, node) -> str:
        operator = node.operator.upper()
        regex_operators = {
            "RLIKE", "NOT RLIKE", "REGEXP", "NOT REGEXP",
            "IREGEXP", "NOT IREGEXP",
        }
        if operator in regex_operators and len(node.children) >= 2:
            value = self.render_node(node.children[0])
            pattern = self.render_node(node.children[1])
            if "IREGEXP" in operator:
                pattern = f"CONCAT('(?i)', {pattern})"
            match = f"regexp_match({pattern}, {value})"
            if operator.startswith("NOT "):
                return (
                    f"({value} IS NOT NULL AND {pattern} IS NOT NULL "
                    f"AND {match} IS NULL)"
                )
            return f"({match} IS NOT NULL)"
        return super().render_comparison(node)

    def _top_clause(self, node, parsed: bool) -> str:
        offset = node.offset if parsed else None
        limit = node.limit if parsed else node.limit_clause
        stored = node.meta.get("virtuoso_top") if parsed else None
        if stored and limit is None:
            offset, limit = stored
        if limit is None:
            return ""
        limit_sql = self.render_node(limit)
        return f"TOP {self.render_node(offset)}, {limit_sql} " if offset is not None else f"TOP {limit_sql} "

    def render_select(self, node) -> str:
        if getattr(node, "parsed_mode", False):
            return self.render_parsed_select(node)
        select_parts = []
        for index, (expr, alias) in enumerate(node.select_expressions, start=1):
            select_parts.append(f"{self._render_value_expression(expr)} AS {alias or f'col_{index}'}")
        if not select_parts:
            select_parts.append("1 AS col_1")
        prefix = "SELECT " + ("DISTINCT " if node.distinct else "") + self._top_clause(node, False)
        parts = [prefix + ", ".join(select_parts)]
        if node.from_clause:
            parts.append(f"FROM {self.render_node(node.from_clause)}")
        if node.where_clause:
            sql = self.render_node(node.where_clause)
            if sql:
                parts.append(f"WHERE {sql}")
        if node.group_by_clause:
            sql = self.render_node(node.group_by_clause)
            if sql.strip():
                parts.append(f"GROUP BY {sql}")
        if node.having_clause:
            parts.append(f"HAVING {self.render_node(node.having_clause)}")
        if node.order_by_clause:
            sql = self.render_node(node.order_by_clause)
            if sql:
                parts.append(f"ORDER BY {sql}")
        lock = self.render_lock_clause(node)
        if lock:
            parts.append(lock)
        return " ".join(parts)

    def render_parsed_select(self, node) -> str:
        prefix = "SELECT " + ("DISTINCT " if node.distinct else "") + self._top_clause(node, True)
        parts = [prefix + ", ".join(self.render_node(item) for item in node.projections)]
        if node.from_clause is not None:
            parts.append("FROM " + self.render_node(node.from_clause))
        if node.where_clause is not None:
            parts.append("WHERE " + self._strip_clause_parentheses(self.render_node(node.where_clause)))
        if node.group_by_clause is not None:
            sql = self.render_node(node.group_by_clause)
            if sql.strip():
                parts.append("GROUP BY " + sql)
        if node.having_clause is not None:
            parts.append("HAVING " + self._strip_clause_parentheses(self.render_node(node.having_clause)))
        if node.order_by_clause is not None:
            sql = self.render_node(node.order_by_clause)
            if sql.strip():
                parts.append("ORDER BY " + sql)
        return " ".join(parts)
