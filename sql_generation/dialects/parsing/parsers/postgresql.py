"""PostgreSQL grammar definition."""

import re

from ast_nodes.sql_syntax_nodes import Binary, Cast
from ast_nodes.function_call_node import FunctionCallNode
from ast_nodes.literal_node import LiteralNode

from ..parser import SQLParser


class PostgreSQLParser(SQLParser):
    """Parser for PostgreSQL syntax, producing the shared ``ast_nodes`` AST."""

    supports_lateral_relations = True
    supports_structural_table_functions = True

    SET_OPERATION_PRECEDENCE = {
        **SQLParser.SET_OPERATION_PRECEDENCE,
        "INTERSECT": 20,
    }
    PRECEDENCE = {
        **SQLParser.PRECEDENCE,
        "ILIKE": 30, "~": 30, "!~": 30, "~*": 30, "!~*": 30,
    }

    supports_values = True
    supports_join_using = True
    supports_natural_join = True
    supports_standard_fetch = True

    def __init__(self):
        super().__init__(identifier_quotes=('"',))

    def _parse_postfix(self, expression):
        expression = self._normalize_function(expression)
        while self._match("::"):
            expression = Cast(expression, self._canonical_type(self._parse_type_name()))
        if self._match("FILTER"):
            self._expect("(")
            self._expect("WHERE")
            expression.meta["filter_where"] = self._parse_expression()
            self._expect(")")
        return expression

    def _normalize_function(self, expression):
        """Convert PostgreSQL spellings to the shared function vocabulary.

        The parser still returns the normal ``FunctionCallNode``; only the
        function name/arguments are canonicalized so another dialect renderer
        never sees PostgreSQL-only function names.
        """
        if not isinstance(expression, FunctionCallNode):
            return expression
        name = expression.function.name.upper()
        if name == "CAST" and len(expression.children) == 2:
            target = expression.children[1]
            if isinstance(target, LiteralNode):
                target.value = self._canonical_type(str(target.value))
                target.metadata["value"] = target.value
        elif name == "CURRENT_SCHEMA":
            expression.function.name = "SCHEMA"
            expression.metadata["function_name"] = "SCHEMA"
        elif name == "CURRENT_DATABASE":
            expression.function.name = "DATABASE"
            expression.metadata["function_name"] = "DATABASE"
        elif name == "DATE_PART" and len(expression.children) == 2:
            part = expression.children[0]
            if isinstance(part, LiteralNode):
                mapping = {
                    "year": "YEAR", "month": "MONTH", "day": "DAY",
                    "doy": "DAYOFYEAR", "dow": "DAYOFWEEK_ZERO_BASED",
                    "hour": "HOUR", "minute": "MINUTE", "second": "SECOND",
                }
                canonical = mapping.get(str(part.value).lower())
                if canonical:
                    expression.function.name = canonical
                    expression.metadata["function_name"] = canonical
                    expression.children = [expression.children[1]]
        return expression

    def _canonical_extract_function(self, part: str):
        if str(part or "").upper() == "DOW":
            return "DAYOFWEEK_ZERO_BASED"
        return super()._canonical_extract_function(part)

    def _canonical_type(self, data_type: str) -> str:
        """Normalize PostgreSQL type spellings into the shared AST vocabulary."""
        normalized = " ".join((data_type or "").upper().split())
        aliases = {
            "TIMESTAMP": "DATETIME",
            "TIMESTAMP WITHOUT TIME ZONE": "DATETIME",
            "TIMESTAMP WITH TIME ZONE": "DATETIME",
            "DOUBLE PRECISION": "DOUBLE",
            "REAL": "FLOAT",
            "BOOLEAN": "BOOLEAN",
            "BOOL": "BOOLEAN",
            "BYTEA": "BLOB",
            "JSONB": "JSON",
        }
        if normalized == "NUMERIC":
            return "DECIMAL"
        numeric_with_precision = re.fullmatch(r"NUMERIC\s*\(([^)]+)\)", normalized)
        if numeric_with_precision:
            return f"DECIMAL({numeric_with_precision.group(1)})"
        decimal_with_precision = re.fullmatch(r"DECIMAL\s*\(([^)]+)\)", normalized)
        if decimal_with_precision:
            return f"DECIMAL({decimal_with_precision.group(1)})"
        return aliases.get(normalized, normalized or data_type)

    def _parse_select_modifier(self):
        if not self._match("DISTINCT"):
            return False, {}
        if not self._match("ON"):
            return True, {}
        self._expect("(")
        expressions = self._comma_list(self._parse_expression)
        self._expect(")")
        return True, {"distinct_on": expressions}

    def _parse_order_item(self):
        item = super()._parse_order_item()
        if self._match("NULLS"):
            if self._current().upper not in {"FIRST", "LAST"}:
                self._error("Expected FIRST or LAST after NULLS")
            item.nulls = self._take().upper
        return item

    def _make_binary(self, left, operator, right):
        mapped = {
            "~": "REGEXP", "!~": "NOT REGEXP",
            "~*": "IREGEXP", "!~*": "NOT IREGEXP",
        }.get(operator, operator)
        return Binary(left, mapped, right)
