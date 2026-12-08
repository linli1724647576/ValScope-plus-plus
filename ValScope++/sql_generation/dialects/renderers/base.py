"""Base SQL renderer for dialect-specific string output."""

from __future__ import annotations

from typing import Any, Iterable, Optional


class DialectRenderer:
    name = "GENERIC"
    identifier_quote = ""

    def explain_sql(self, statement: str) -> str:
        return f"EXPLAIN {statement}"

    def insert_values_sql(self, table_name, columns, rows):
        if not rows:
            return ""
        values_sql = ", ".join(f"({', '.join(row)})" for row in rows)
        return f"INSERT INTO {table_name} ({', '.join(columns)}) VALUES {values_sql};"

    def render_node(self, node) -> str:
        if node is None:
            return ""
        if getattr(node, "is_parsed_sql_node", False):
            return node.to_sql(self.dialect)
        node_type = node.__class__.__name__
        if node_type == "ArithmeticNode":
            return self.render_arithmetic(node)
        if node_type == "LogicalNode":
            return self.render_logical(node)
        if node_type == "ComparisonNode":
            return self.render_comparison(node)
        if node_type == "CaseNode":
            return self.render_case(node)
        if node_type == "LiteralNode":
            return self.render_literal_node(node)
        if node_type == "ColumnReferenceNode":
            return self.render_column_reference(node)
        if node_type == "TableReferenceNode":
            return self.render_table_reference(node)
        if node_type == "TableFunctionNode":
            return self.render_table_function(node)
        if node_type == "ValuesNode":
            return self.render_values(node)
        if node_type == "JoinNode":
            return self.render_join_node(node)
        if node_type == "ParenthesizedNode":
            sql = self.render_node(node.expression)
            return sql if self._has_full_outer_parentheses(sql) else f"({sql})"
        if node_type == "AliasReferenceNode":
            return self.render_alias_reference(node)
        if node_type == "LimitNode":
            return self.render_limit(node)
        if node_type == "OrderByNode":
            return self.render_order_by(node)
        if node_type == "GroupByNode":
            return self.render_group_by(node)
        if node_type == "FunctionCallNode":
            return self.render_function_call(node)
        if node_type == "SubqueryNode":
            return self.render_subquery(node)
        if node_type == "FromNode":
            return self.render_from(node)
        if node_type == "SelectNode":
            return self.render_select(node)
        if node_type == "SetOperationNode":
            return self.render_set_operation(node)
        if node_type == "WithNode":
            return self.render_with(node)
        if node_type == "WithSelectNode":
            return self.render_with_select(node)
        if node_type == "CreateTableNode":
            return self.render_create_table(node)
        raise NotImplementedError(
            f"{self.__class__.__name__} cannot render {node.__class__.__name__}"
        )

    def render_arithmetic(self, node) -> str:
        if len(node.children) == 1:
            return f"{node.operator}{self.render_node(node.children[0])}"
        if len(node.children) != 2:
            return ""
        left = self.render_node(node.children[0])
        right = self.render_node(node.children[1])
        if node.operator in {"/", "%"} and not node.metadata.get("parsed_sql"):
            return f"({left} {node.operator} NULLIF({right}, 0))"
        return f"({left} {node.operator} {right})"

    def render_logical(self, node) -> str:
        if node.operator == "NOT":
            if node.children:
                child = node.children[0]
                operand = self.render_node(child)
                if not node.metadata.get("preserve_operand_parentheses", False):
                    child_is_parenthesized = child.__class__.__name__ == "ParenthesizedNode"
                    child_is_subquery = child.__class__.__name__ == "SubqueryNode"
                    child_is_compound_logic = (
                        child.__class__.__name__ == "LogicalNode"
                        and len(getattr(child, "children", ())) > 1
                    )
                    if (child_is_parenthesized or child_is_subquery
                            or child_is_compound_logic):
                        # NOT binds to the complete compound operand. Do not
                        # strip its parentheses into ``NOT a = 1 AND b = 2``.
                        if not self._has_full_outer_parentheses(operand):
                            operand = f"({operand})"
                    else:
                        operand = self._strip_clause_parentheses(operand)
                return f"NOT {operand}"
            return "NOT"
        if not node.children:
            return ""
        if len(node.children) == 1:
            return self.render_node(node.children[0])
        sql_parts = []
        for child in node.children:
            rendered = self.render_node(child)
            preserve = node.metadata.get("preserve_child_groups", False)
            if (
                not preserve
                and child.__class__.__name__ != "ParenthesizedNode"
                and (not isinstance(child, type(node)) or child.operator == node.operator)
            ):
                rendered = self._strip_clause_parentheses(rendered)
            sql_parts.append(rendered)
        sql_parts = [sql for sql in sql_parts if sql]
        if not sql_parts:
            return ""
        return f"({f' {node.operator} '.join(sql_parts)})"

    def render_comparison(self, node) -> str:
        if not node.children:
            return ""
        left = self.render_node(node.children[0])
        if node.operator in {"IS NULL", "IS NOT NULL"}:
            return f"({left} {node.operator})"
        if node.operator in {"EXISTS", "NOT EXISTS"}:
            subquery_sql = self.render_node(node.children[0])
            if not (subquery_sql.startswith("(") and subquery_sql.endswith(")")):
                subquery_sql = f"({subquery_sql})"
            return f"{node.operator}{subquery_sql}"
        if node.operator in {"IN", "NOT IN"}:
            query = getattr(node, "query", None)
            if query is not None:
                return f"({left} {node.operator} ({self.render_node(query)}))"
            values = getattr(node, "values", node.children[1:])
            if len(values) == 1 and values[0].__class__.__name__ == "SubqueryNode":
                return f"({left} {node.operator} {self.render_node(values[0])})"
            return f"({left} {node.operator} ({', '.join(self.render_node(value) for value in values)}))"
        if len(node.children) < 2:
            return f"{left} IS NOT NULL" if left else ""
        right = self.render_node(node.children[1])
        if not right:
            return f"{left} IS NOT NULL" if left else ""
        if node.operator in {"BETWEEN", "NOT BETWEEN"} and len(node.children) >= 3:
            right2 = self.render_node(node.children[2])
            return f"({self._strip_clause_parentheses(left)} {node.operator} {right} AND {right2})"
        return f"({left} {self.render_comparison_operator(node.operator)} {right})"

    def render_comparison_operator(self, operator: str) -> str:
        return operator

    def render_case(self, node) -> str:
        parts = ["CASE"]
        if getattr(node, "operand", None) is not None:
            parts.append(self.render_node(node.operand))
        for condition, result in node.when_clauses:
            parts.append(
                f"WHEN {self.render_node(condition)} THEN {self.render_node(result)}"
            )
        if node.else_clause:
            parts.append(f"ELSE {self.render_node(node.else_clause)}")
        parts.append("END")
        return " ".join(parts)

    def render_literal_node(self, node) -> str:
        if str(node.data_type or "").upper() in {"BOOLEAN", "BOOL"}:
            return "TRUE" if bool(node.value) else "FALSE"
        return self.literal(node.value, node.data_type)

    def render_column_reference(self, node) -> str:
        parts = ([node.table_alias] if node.table_alias else []) + [node.column.name]
        quotes = getattr(node, "quotes", [])
        rendered = []
        for index, part in enumerate(parts):
            quote = quotes[index] if index < len(quotes) else None
            rendered.append(f"{quote}{part.replace(quote, quote + quote)}{quote}" if quote else part)
        return ".".join(rendered)

    def render_table_reference(self, node) -> str:
        sql = self.render_node(node.name)
        if not node.alias:
            return sql
        alias = self.render_node(node.alias)
        # Parsed relations may already carry the alias in ``name``. Avoid
        # producing invalid SQL such as ``t3 AS t1 t1``.
        suffix = f" AS {alias}"
        if sql.endswith(suffix) or sql.endswith(f" {alias}"):
            return sql
        return f"{sql}{suffix}"

    def render_lateral_relation(self, sql: str) -> str:
        raise NotImplementedError(f"{type(self).__name__} does not support LATERAL")

    def render_table_function(self, node) -> str:
        raise NotImplementedError(f"{type(self).__name__} does not support table functions")

    def _render_table_function_sql(self, node) -> str:
        sql = self.render_node(node.function)
        if node.lateral:
            sql = self.render_lateral_relation(sql)
        if node.alias:
            alias = node.alias if isinstance(node.alias, str) else self.render_node(node.alias)
            sql += f" AS {alias}"
        if node.column_names:
            names = [name if isinstance(name, str) else self.render_node(name) for name in node.column_names]
            sql += "(" + ", ".join(names) + ")"
        return sql

    def render_join_node(self, node) -> str:
        prefix = "" if node.kind.upper() == "INNER" else f"{node.kind} "
        if getattr(node, "natural", False):
            prefix = "NATURAL " + prefix
        from data_structures.table import Table

        if isinstance(node.relation, Table):
            relation_sql = node.relation.name
            if node.alias:
                relation_sql += f" AS {node.alias}"
        else:
            relation_sql = self.render_node(node.relation)
        sql = f"{prefix}JOIN {relation_sql}"
        if node.condition is not None:
            condition_sql = self.render_node(node.condition)
            sql += " ON " + self._strip_clause_parentheses(condition_sql)
        elif getattr(node, "using_columns", None):
            columns = ", ".join(
                column if isinstance(column, str) else self.render_node(column)
                for column in node.using_columns
            )
            sql += f" USING ({columns})"
        return sql

    def render_alias_reference(self, node) -> str:
        return node.alias

    def render_limit(self, node) -> str:
        return str(node.value)

    def render_order_by(self, node) -> str:
        if getattr(node, "all_columns", False):
            sql = "ALL"
            if node.all_direction:
                sql += f" {node.all_direction}"
            if node.all_nulls:
                sql += f" NULLS {node.all_nulls}"
            return sql
        if not node.expressions:
            return ""
        return ", ".join(
            f"{self.render_node(expr)} {direction}"
            for expr, direction in node.expressions
        )

    def render_group_by(self, node) -> str:
        if getattr(node, "all_columns", False):
            return "ALL"
        if not node.expressions:
            return ""
        return ", ".join(self.render_node(expr) for expr in node.expressions)

    def render_function_call(self, node) -> str:
        function_mapper = getattr(getattr(self, "dialect", None), "functions", None)
        if function_mapper is not None:
            custom_sql = function_mapper.render(self, node)
            if custom_sql is not None:
                return custom_sql
            function_name = self.function_name(
                function_mapper.function_name(node.function.name)
            )
        else:
            function_name = self.function_name(node.function.name)
        args = [self.render_node(child) for child in node.children]
        distinct_prefix = "DISTINCT " if getattr(node, "distinct", False) else ""

        if node.function.name == "COUNT_DISTINCT" and node.children:
            return f"COUNT(DISTINCT {self.render_node(node.children[0])})"
        if node.function.name == "SUM_DISTINCT" and node.children:
            return f"SUM(DISTINCT {self.render_node(node.children[0])})"

        if node.function.name == "GROUP_CONCAT" and args:
            return f"GROUP_CONCAT({', '.join(args)} ORDER BY {args[0]})"

        if node.function.name in {"DATE_ADD", "DATE_SUB", "ADDDATE", "SUBDATE"} and len(node.children) >= 3:
            date_expr = self.render_node(node.children[0])
            interval_unit = self.render_node(node.children[1])
            interval_value = self.render_node(node.children[2])
            if interval_unit.startswith("'") and interval_unit.endswith("'"):
                interval_unit = interval_unit[1:-1]
            operator = "+" if node.function.name in {"DATE_ADD", "ADDDATE"} else "-"
            return f"{date_expr} {operator} INTERVAL {interval_value} {interval_unit}"

        if node.function.name in {
            "JSON_SET",
            "JSON_INSERT",
            "JSON_REPLACE",
            "JSON_REMOVE",
            "JSON_EXTRACT",
            "JSON_VALUE",
        }:
            params_sql = []
            for index, child in enumerate(node.children):
                child_sql = self.render_node(child)
                is_path_arg = (
                    node.function.name in {"JSON_SET", "JSON_INSERT", "JSON_REPLACE"}
                    and index % 2 == 1
                ) or (
                    node.function.name in {"JSON_EXTRACT", "JSON_REMOVE"}
                    and index >= 1
                ) or (
                    node.function.name == "JSON_VALUE"
                    and index == 1
                )
                if is_path_arg and not (child_sql.startswith("'") and child_sql.endswith("'")):
                    child_sql = f"'{child_sql}'"
                params_sql.append(child_sql)
            return f"{node.function.name}({', '.join(params_sql)})"

        if node.function.func_type == "window":
            return self.render_window_function(node, function_name, args)

        if node.function.name == "CONVERT":
            return f"{function_name}({args[0]}, {self._unquote_sql_value(args[1])})"
        if node.function.name == "CAST":
            return f"{function_name}({args[0]} AS {self._unquote_sql_value(args[1])})"
        if node.function.name == "DIV":
            return f"{args[0]} {function_name} {args[1]}"
        if node.function.name == "TRIM":
            return f"{function_name}( BOTH {args[0]} FROM {args[1]})"
        if node.function.name == "TIMESTAMPDIFF":
            return f"{function_name}({self._unquote_sql_value(args[0])}, {args[1]}, {args[2]})"
        return f"{function_name}({distinct_prefix}{', '.join(args)})"

    @staticmethod
    def _unquote_sql_value(sql: str) -> str:
        """Remove one matching SQL quote pair without truncating identifiers."""
        if len(sql) >= 2 and sql[0] == sql[-1] and sql[0] in {"'", '"'}:
            return sql[1:-1]
        return sql

    def render_window_function(self, node, function_name: str, args) -> str:
        window_parts = []
        partition_by = node.metadata.get("partition_by", [])
        if partition_by:
            window_parts.append(f"PARTITION BY {', '.join(partition_by)}")

        order_by = node.metadata.get("order_by", [])
        if not order_by and node.function.name in {
            "ROW_NUMBER",
            "RANK",
            "DENSE_RANK",
            "NTILE",
            "LEAD",
            "LAG",
            "PERCENT_RANK",
            "CUME_DIST",
        }:
            order_by = ["(0 + 1)"]
        if order_by:
            window_parts.append(f"ORDER BY {', '.join(order_by)}")

        frame = getattr(node, "window_frame", None)
        frame_clause = self.render_node(frame) if frame is not None else node.metadata.get("frame_clause")
        if frame_clause:
            window_parts.append(frame_clause)

        window_clause = f"OVER ({' '.join(window_parts)})"
        return f"{function_name}({', '.join(args)}) {window_clause}"

    def render_subquery(self, node) -> str:
        select_sql = self.render_node(node.select_node)
        relation_sql = f"({select_sql})"
        if node.metadata.get("lateral"):
            relation_sql = self.render_lateral_relation(relation_sql)
        if node.alias:
            alias = self.render_node(node.alias_node) if node.alias_node else node.alias
            relation_sql += f" AS {alias}"
            if node.column_alias_nodes:
                columns = ", ".join(
                    self.render_node(column) for column in node.column_alias_nodes
                )
                relation_sql += f"({columns})"
            return relation_sql
        return relation_sql

    def render_values(self, node) -> str:
        rows = [
            "(" + ", ".join(self.render_node(value) for value in row) + ")"
            for row in node.rows
        ]
        return "VALUES " + ", ".join(rows)

    def render_from(self, node) -> str:
        if node.parsed_relations:
            relations = ", ".join(self.render_node(item) for item in node.parsed_relations)
            joins = " ".join(self.render_node(join) for join in node.joins)
            return f"{relations} {joins}".strip()
        if not node.table_references:
            return ""
        from data_structures.table import Table

        parts = []
        first_table = node.table_references[0]
        first_alias = node.aliases[0]
        if isinstance(first_table, Table):
            table_sql = node._add_index_hint(f"{first_table.name} AS {first_alias}", first_table)
            parts.append(table_sql)
        else:
            parts.append(self.render_node(first_table))

        for join in node.joins:
            parts.append(self.render_join_node(join))
        return " ".join(parts)

    def render_select(self, node) -> str:
        if getattr(node, "parsed_mode", False):
            return self.render_parsed_select(node)
        parts = []
        select_parts = []
        for index, (expr, alias) in enumerate(node.select_expressions, start=1):
            expr_sql = self.render_node(expr)
            select_parts.append(f"{expr_sql} AS {alias or f'col_{index}'}")
        if not select_parts:
            select_parts.append("1 AS col_1")
        distinct_str = "DISTINCT " if node.distinct else ""
        parts.append(f"SELECT {distinct_str}{', '.join(select_parts)}")
        if node.from_clause:
            parts.append(f"FROM {self.render_node(node.from_clause)}")
        else:
            parts.append("FROM DUAL")
        if node.where_clause:
            where_sql = self.render_node(node.where_clause)
            if where_sql:
                parts.append(f"WHERE {where_sql}")
        if node.group_by_clause:
            group_by_sql = self.render_node(node.group_by_clause)
            if group_by_sql.strip():
                parts.append(f"GROUP BY {group_by_sql}")
        if node.having_clause:
            having_sql = self.render_node(node.having_clause)
            if having_sql:
                parts.append(f"HAVING {having_sql}")
        if node.order_by_clause:
            order_by_sql = self.render_node(node.order_by_clause)
            if order_by_sql:
                parts.append(f"ORDER BY {order_by_sql}")
        if node.limit_clause and not node.meta.get("fetch_kind"):
            parts.append(f"LIMIT {self.render_node(node.limit_clause)}")
        if node.offset is not None:
            parts.append(f"OFFSET {self.render_node(node.offset)}" +
                         (" ROWS" if node.meta.get("offset_rows") else ""))
        if node.meta.get("fetch_kind"):
            parts.append(f"FETCH {node.meta['fetch_kind']} "
                         f"{self.render_node(node.limit_clause)} ROWS ONLY")
        lock_clause = self.render_lock_clause(node)
        if lock_clause:
            parts.append(lock_clause)
        return " ".join(parts)

    def render_parsed_select(self, node) -> str:
        parts = [
            "SELECT "
            + ("DISTINCT " if node.distinct else "")
            + ", ".join(self.render_node(item) for item in node.projections)
        ]
        if node.from_clause is not None:
            parts.append("FROM " + self.render_node(node.from_clause))
        if node.where_clause is not None:
            parts.append("WHERE " + self._strip_clause_parentheses(self.render_node(node.where_clause)))
        if node.group_by_clause is not None:
            group_by_sql = self.render_node(node.group_by_clause)
            if group_by_sql.strip():
                parts.append("GROUP BY " + group_by_sql)
        if node.having_clause is not None:
            parts.append("HAVING " + self._strip_clause_parentheses(self.render_node(node.having_clause)))
        if node.order_by_clause is not None:
            order_by_sql = self.render_node(node.order_by_clause)
            if order_by_sql.strip():
                parts.append("ORDER BY " + order_by_sql)
        fetch_kind = node.meta.get("fetch_kind")
        if node.limit is not None and fetch_kind is None:
            parts.append("LIMIT " + self.render_node(node.limit))
        if node.offset is not None:
            offset = "OFFSET " + self.render_node(node.offset)
            if node.meta.get("offset_rows"):
                offset += " ROWS"
            parts.append(offset)
        if fetch_kind is not None:
            count = "" if node.meta.get("fetch_count_omitted") else " " + self.render_node(node.limit)
            parts.append(f"FETCH {fetch_kind}{count} ROWS ONLY")
        return " ".join(parts)

    @staticmethod
    def _strip_clause_parentheses(sql: str) -> str:
        if not (sql.startswith("(") and sql.endswith(")")):
            return sql
        depth = 0
        for index, char in enumerate(sql):
            if char == "(":
                depth += 1
            elif char == ")":
                depth -= 1
                if depth == 0 and index != len(sql) - 1:
                    return sql
        return sql[1:-1]

    @staticmethod
    def _has_full_outer_parentheses(sql: str) -> bool:
        if not (sql.startswith("(") and sql.endswith(")")):
            return False
        depth = 0
        for index, char in enumerate(sql):
            if char == "(": depth += 1
            elif char == ")":
                depth -= 1
                if depth == 0 and index != len(sql) - 1: return False
        return depth == 0

    def render_lock_clause(self, node) -> str:
        if not node.for_update:
            return ""
        dialect = getattr(self, "dialect", None)
        dialect_name = dialect.name.lower() if dialect else ""
        if dialect_name in {"mysql", "mariadb", "tidb", "oceanbase", "polardb", "percona"}:
            if node.for_update in {"share", "key share"}:
                return "LOCK IN SHARE MODE" if dialect and dialect.supports_share_lock_mode() else ""
            return "FOR UPDATE"
        return f"FOR {node.for_update.upper()}"

    def render_set_operation(self, node) -> str:
        if not node.queries or len(node.queries) < 2:
            return ""
        query_sqls = []
        dialect = getattr(self, "dialect", None)
        is_polardb = dialect is not None and dialect.name.lower() == "polardb"
        for query in node.queries:
            sql = self.render_node(query).strip()
            if sql:
                if not is_polardb and self._set_operand_requires_parentheses(query):
                    if not self._has_full_outer_parentheses(sql):
                        sql = f"({sql})"
                query_sqls.append(sql)
        if len(query_sqls) < 2:
            return ""
        operations = node.operations[: len(query_sqls) - 1]
        if len(operations) < len(query_sqls) - 1:
            operations.extend([node.operation_type] * (len(query_sqls) - 1 - len(operations)))
        parts = [query_sqls[0]]
        for operation, sql in zip(operations, query_sqls[1:]):
            parts.append(operation if getattr(node, "parsed_mode", False) else self.render_set_operation_operator(operation))
            parts.append(sql)
        return " ".join(parts).strip()

    @staticmethod
    def _set_operand_requires_parentheses(query) -> bool:
        node_type = query.__class__.__name__
        if node_type == "SetOperationNode":
            return True
        if node_type != "SelectNode":
            return False
        return any(
            getattr(query, attribute, None) is not None
            for attribute in ("order_by_clause", "limit_clause", "limit", "offset")
        )

    def render_set_operation_operator(self, operation: str) -> str:
        dialect = getattr(self, "dialect", None)
        operation = operation.upper()
        if (
            dialect is not None
            and operation in {"EXCEPT", "INTERSECT"}
            and (
                not dialect.supports_except_operator()
                or not dialect.supports_intersect_operator()
            )
        ):
            return "UNION ALL"
        return operation

    def render_with(self, node) -> str:
        if node.parsed_ctes:
            recursive = "RECURSIVE " if node.recursive else ""
            ctes = ", ".join(self.render_node(cte) for cte in node.parsed_ctes)
            return f"WITH {recursive}{ctes} {self.render_node(node.statement)}"
        if not node.ctes:
            return ""
        cte_parts = []
        for name, select_node, _ in node.ctes:
            cte_sql = self.render_node(select_node)
            if not self._has_full_outer_parentheses(cte_sql):
                cte_sql = f"({cte_sql})"
            cte_parts.append(f"{name} AS {cte_sql}")
        prefix = f"WITH {', '.join(cte_parts)}"
        statement = getattr(node, "statement", None)
        return f"{prefix} {self.render_node(statement)}" if statement is not None else prefix

    def render_with_select(self, node) -> str:
        return f"{self.render_node(node.with_node)} {self.render_node(node.select_node)}".strip()

    def render_create_table(self, node) -> str:
        dialect = getattr(self, "dialect", None)
        capabilities = getattr(dialect, "capabilities", None)
        if node.temporary and capabilities is not None and not capabilities.supports_temporary_table_as:
            raise NotImplementedError(
                f"{dialect.name} does not support CREATE TEMPORARY TABLE AS materialization"
            )
        temporary = "TEMPORARY " if node.temporary else ""
        if_not_exists = "IF NOT EXISTS " if node.if_not_exists else ""
        name = self.quote_identifier(node.table_name)
        options = self.create_table_options_sql()
        options_sql = f" {options}" if options else ""
        query = self.render_node(node.query)
        return f"CREATE {temporary}TABLE {if_not_exists}{name}{options_sql} AS {query}"

    def create_table_options_sql(self) -> str:
        return ""

    def quote_identifier(self, identifier: str) -> str:
        if not self.identifier_quote:
            return identifier
        quote = self.identifier_quote
        escaped = str(identifier).replace(quote, quote + quote)
        return f"{quote}{escaped}{quote}"

    def create_database_sql(self, db_name: str) -> str:
        return f"CREATE DATABASE {db_name};"

    def use_database_sql(self, db_name: str) -> str:
        return f"USE {db_name};"

    def drop_database_sql(self, db_name: str) -> str:
        return f"DROP DATABASE IF EXISTS {db_name};"

    def column_definition(
        self,
        col_name: str,
        data_type: str,
        nullable: bool,
        is_primary_key: bool = False,
    ) -> str:
        nullable_str = "NULL" if nullable else "NOT NULL"
        return f"{col_name} {data_type} {nullable_str}"

    def primary_key_constraint(self, primary_key: str) -> str:
        return f"PRIMARY KEY ({primary_key})"

    def datetime_literal(
        self,
        year: int,
        month: int,
        day: int,
        hour: int = 0,
        minute: int = 0,
        second: int = 0,
    ) -> str:
        if hour == 0 and minute == 0 and second == 0:
            return f"'{year:04d}-{month:02d}-{day:02d}'"
        return f"'{year:04d}-{month:02d}-{day:02d} {hour:02d}:{minute:02d}:{second:02d}'"

    def function_name(self, function_name: str) -> str:
        return function_name

    def literal(self, value: Any, data_type: Optional[str]) -> str:
        if value is None:
            return "NULL"
        data_type = (data_type or "UNKNOWN").upper()
        base_type = data_type.split("(", 1)[0].strip()
        value_str = str(value)
        if base_type in {
            "VARCHAR",
            "CHAR",
            "TEXT",
            "TINYTEXT",
            "MEDIUMTEXT",
            "LONGTEXT",
            "STRING",
            "ENUM",
            "SET",
            "DATE",
            "TIME",
            "DATETIME",
            "TIMESTAMP",
            "JSON",
            "JSONB",
        }:
            if self._is_quoted(value_str):
                return value_str
            return f"'{self._escape_string(value_str)}'"
        if data_type in {"BOOLEAN", "BOOL"}:
            return str(value).upper()
        return value_str

    def create_index_sql(
        self,
        table_name: str,
        index_name: str,
        columns: Iterable[str],
        is_unique: bool = False,
    ) -> str:
        unique_clause = "UNIQUE " if is_unique else ""
        columns_str = ", ".join(columns)
        return f"CREATE {unique_clause}INDEX {index_name} ON {table_name} ({columns_str});"

    def session_settings_sql(self) -> str:
        return ""

    def bit_literal(self, value: int, bit_count: int) -> str:
        return "b'" + bin(int(value))[2:].zfill(int(bit_count)) + "'"

    def _escape_string(self, value: str) -> str:
        safe_value = "".join(char for char in value if ord(char) < 128)
        return safe_value.replace("'", "''")

    def _is_quoted(self, value: str) -> bool:
        return (value.startswith("'") and value.endswith("'")) or (
            value.startswith('"') and value.endswith('"')
        )
