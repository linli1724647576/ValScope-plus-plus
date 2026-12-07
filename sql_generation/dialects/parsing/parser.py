"""Recursive-descent statement parser with a Pratt expression parser."""

from __future__ import annotations

from .errors import SQLParseError
from .lexer import Lexer
from ast_nodes.sql_syntax_nodes import (
    Between, Binary, Case, CaseWhen, Cast, ColumnReference, CommonTableExpression, Exists, Function, Identifier,
    InPredicate, IsPredicate, Join, Literal, OrderItem, ParsedSelect,
    Quantified, SelectItem, SetOperation, Star, SubqueryExpression, SubqueryReference,
    TableReference, Unary, Window, WindowFrame, WindowFrameBound, WithStatement,
)
from .token import Token, TokenKind
from ast_nodes.parenthesized_node import ParenthesizedNode
from ast_nodes.table_function_node import TableFunctionNode
from ast_nodes.values_node import ValuesNode
from ast_nodes.group_by_node import GroupByNode
from ast_nodes.order_by_node import OrderByNode


class SQLParser:
    CLAUSES = {
        "FROM", "WHERE", "GROUP", "HAVING", "ORDER", "LIMIT", "OFFSET",
        "FETCH", "UNION", "INTERSECT", "EXCEPT", "JOIN", "INNER", "LEFT",
        "RIGHT", "FULL", "CROSS", "NATURAL", "SEMI", "ANTI", "ON", "USING",
    }
    PRECEDENCE = {"OR": 10, "AND": 20, "=": 30, "!=": 30, "<>": 30, "<": 30, "<=": 30, ">": 30, ">=": 30, "LIKE": 30, "REGEXP": 30, "IS": 30, "IN": 30, "BETWEEN": 30, "||": 40, "+": 50, "-": 50, "*": 60, "/": 60, "%": 60}
    SET_OPERATION_PRECEDENCE = {"UNION": 10, "INTERSECT": 10, "EXCEPT": 10}
    supports_comma_limit = False
    supports_lateral_relations = False
    supports_structural_table_functions = False
    supports_values = False
    supports_join_using = False
    supports_natural_join = False
    supports_semi_anti_join = False
    supports_standard_fetch = False
    supports_group_by_all = False
    supports_order_by_all = False

    def __init__(self, *, identifier_quotes: tuple[str, ...] = ('"', '`')):
        self.identifier_quotes = identifier_quotes
        self.tokens: list[Token] = []
        self.index = 0

    def parse(self, sql: str):
        self.tokens = Lexer(sql, identifier_quotes=self.identifier_quotes).tokenize()
        self.index = 0
        statements = []
        while not self._at(TokenKind.EOF):
            statements.append(self._parse_statement())
            if not self._match(";") and not self._at(TokenKind.EOF):
                self._error("Expected ';' between statements")
        return [statement.bind_parents() for statement in statements]

    def parse_one(self, sql: str):
        statements = self.parse(sql)
        if len(statements) != 1:
            token = self._current()
            raise SQLParseError(f"Expected one statement, got {len(statements)}", line=token.line, column=token.column)
        return statements[0]

    def _parse_statement(self):
        if self._match("("):
            statement = self._parse_statement()
            self._expect(")")
            return self._parse_set_tail(statement)
        if self._match("WITH"):
            return self._parse_with()
        if self._match("SELECT"):
            return self._parse_query_after_select()
        if self.supports_values and self._match("VALUES"):
            return self._parse_set_tail(self._parse_values())
        expected = "SELECT, WITH, or VALUES" if self.supports_values else "SELECT or WITH"
        self._error(f"Expected {expected} statement")

    def _parse_with(self):
        recursive = self._match("RECURSIVE")
        ctes = []
        while True:
            name = self._parse_identifier()
            columns = []
            if self._match("("):
                columns = self._comma_list(self._parse_identifier)
                self._expect(")")
            self._expect("AS")
            self._expect("(")
            query = self._parse_statement()
            self._expect(")")
            ctes.append(CommonTableExpression(name, query, columns))
            if not self._match(","):
                break
        return WithStatement(ctes, self._parse_statement(), recursive)

    def _parse_query_after_select(self):
        return self._parse_set_tail(self._parse_select())

    def _parse_set_tail(self, query, min_precedence=0):
        while self._current().upper in {"UNION", "INTERSECT", "EXCEPT"}:
            operator_name = self._current().upper
            precedence = self.SET_OPERATION_PRECEDENCE[operator_name]
            if precedence < min_precedence:
                break
            operator = self._take().upper
            if self._match("ALL"):
                operator += " ALL"
            elif self._match("DISTINCT"):
                operator += " DISTINCT"
            if self._match("("):
                right = self._parse_statement()
                self._expect(")")
            elif self.supports_values and self._match("VALUES"):
                right = self._parse_values()
            else:
                self._expect("SELECT")
                right = self._parse_select()
            right = self._parse_set_tail(right, precedence + 1)
            query = SetOperation(operator, query, right)
        return query

    def _parse_values(self):
        rows = []
        while True:
            self._expect("(")
            if self._at(")"):
                self._error("VALUES rows cannot be empty")
            rows.append(self._comma_list(self._parse_expression))
            self._expect(")")
            if not self._match(","):
                break
        try:
            return ValuesNode(rows)
        except ValueError as error:
            self._error(str(error))

    def _parse_select(self) -> ParsedSelect:
        distinct, select_metadata = self._parse_select_modifier()
        result = ParsedSelect(self._comma_list(self._parse_select_item), distinct)
        result.meta.update(select_metadata)
        if self._match("FROM"):
            relations = [self._parse_relation()]
            joins = []
            while True:
                if self._match(","):
                    relations.append(self._parse_relation())
                    continue
                join_spec = self._parse_join_kind()
                if join_spec is None:
                    break
                join_kind, natural = join_spec
                relation = self._parse_relation()
                condition = None
                using_columns = []
                if self._match("ON"):
                    condition = self._parse_expression()
                elif self._match("USING"):
                    if not self.supports_join_using:
                        self._error("JOIN USING is not supported by this dialect")
                    self._expect("(")
                    using_columns = self._comma_list(self._parse_identifier)
                    self._expect(")")
                joins.append(
                    Join(
                        relation,
                        join_kind,
                        condition,
                        using_columns=using_columns,
                        natural=natural,
                    )
                )
            result.set_parsed_from(relations, joins)
        if self._match("WHERE"):
            result.where = self._parse_expression()
        if self._match("GROUP"):
            self._expect("BY")
            if self.supports_group_by_all and self._match("ALL"):
                result.group_by_clause = GroupByNode(all_columns=True)
            else:
                result.group_by = self._comma_list(self._parse_expression)
        if self._match("HAVING"):
            result.having = self._parse_expression()
        if self._match("ORDER"):
            self._expect("BY")
            if self.supports_order_by_all and self._match("ALL"):
                direction = (
                    self._take().upper
                    if self._current().upper in {"ASC", "DESC"}
                    else None
                )
                nulls = None
                if self._match("NULLS"):
                    if self._current().upper not in {"FIRST", "LAST"}:
                        self._error("Expected FIRST or LAST after NULLS")
                    nulls = self._take().upper
                result.order_by_clause = OrderByNode(
                    all_columns=True,
                    all_direction=direction,
                    all_nulls=nulls,
                )
            else:
                result.order_by = self._comma_list(self._parse_order_item)
        if self._match("LIMIT"):
            first = self._parse_expression(70)
            if self._match(","):
                if not self.supports_comma_limit:
                    self._error("LIMIT offset, count is not supported by this dialect", self.tokens[self.index - 1])
                result.offset, result.limit = first, self._parse_expression(70)
            else:
                result.limit = first
        if self._match("OFFSET"):
            result.offset = self._parse_expression(70)
            if self.supports_standard_fetch and self._current().upper in {"ROW", "ROWS"}:
                self._take()
                result.meta["offset_rows"] = True
        if self._match("FETCH"):
            if not self.supports_standard_fetch:
                self._error("FETCH pagination is not supported by this dialect")
            if self._current().upper not in {"FIRST", "NEXT"}:
                self._error("Expected FIRST or NEXT after FETCH")
            result.meta["fetch_kind"] = self._take().upper
            if self._current().upper in {"ROW", "ROWS"}:
                result.limit = Literal("1", "number")
                result.meta["fetch_count_omitted"] = True
            else:
                result.limit = self._parse_expression(70)
            if self._current().upper not in {"ROW", "ROWS"}:
                self._error("Expected ROW or ROWS in FETCH clause")
            self._take()
            self._expect("ONLY")
        return result

    def _parse_select_modifier(self):
        return self._match("DISTINCT"), {}

    def _parse_join_kind(self):
        natural = self._match("NATURAL")
        if natural and not self.supports_natural_join:
            self._error("NATURAL JOIN is not supported by this dialect")
        if self._match("JOIN"):
            return "INNER", natural
        kinds = ["INNER", "LEFT", "RIGHT", "FULL", "CROSS"]
        if self.supports_semi_anti_join:
            kinds.extend(("SEMI", "ANTI"))
        for kind in kinds:
            if self._match(kind):
                if natural and kind == "CROSS":
                    self._error("NATURAL CROSS JOIN is not valid SQL")
                self._match("OUTER")
                self._expect("JOIN")
                return kind, natural
        if natural:
            self._error("Expected JOIN after NATURAL")
        return None

    def _parse_relation(self):
        lateral = self._match("LATERAL") if self.supports_lateral_relations else False
        if self._match("("):
            query = self._parse_statement()
            self._expect(")")
            alias, columns = self._parse_relation_alias()
            relation = SubqueryReference(query, alias, columns)
            relation.metadata["lateral"] = lateral
            return relation
        identifier = self._parse_identifier()
        if self._match("("):
            arguments = [] if self._at(")") else self._comma_list(self._parse_expression)
            self._expect(")")
            if self.supports_structural_table_functions:
                alias, columns = self._parse_relation_alias()
                return TableFunctionNode(Function(identifier, arguments), alias, columns, lateral=lateral)
            function_sql = (
                f"{identifier.to_sql()}("
                f"{', '.join(argument.sql() for argument in arguments)}"
                ")"
            )
            return TableReference(Identifier([function_sql]), self._parse_optional_alias())
        if lateral:
            self._error("LATERAL requires a subquery or table function")
        return TableReference(identifier, self._parse_optional_alias())

    def _parse_relation_alias(self):
        alias = self._parse_optional_alias()
        columns = []
        if alias and self._match("("):
            columns = self._comma_list(self._parse_identifier)
            self._expect(")")
        return alias, columns

    def _parse_optional_alias(self):
        if self._match("AS"):
            return self._parse_identifier()
        if self._is_identifier(self._current()) and self._current().upper not in self.CLAUSES:
            return self._parse_identifier()
        return None

    def _parse_select_item(self):
        expression = self._parse_expression()
        return SelectItem(expression, self._parse_optional_alias())

    def _parse_order_item(self):
        expression = self._parse_expression()
        direction = self._take().upper if self._current().upper in {"ASC", "DESC"} else None
        return OrderItem(expression, direction)

    def _parse_expression(self, minimum=0):
        token = self._take()
        if token.upper == "EXISTS":
            left = Exists(self._parse_parenthesized_query())
        elif token.upper in {"ANY", "ALL", "SOME"}:
            self._expect("(")
            if self._starts_query():
                query, values = self._parse_statement(), []
            else:
                query, values = None, self._comma_list(self._parse_expression)
            self._expect(")")
            left = Quantified(token.upper, query, values)
        elif token.upper == "NOT" and self._current().upper == "EXISTS":
            self._take()
            left = Exists(self._parse_parenthesized_query(), True)
        elif token.upper == "NOT":
            # SQL NOT binds below comparisons (including IN/BETWEEN/IS),
            # but above AND/OR. Arithmetic unary operators bind tighter.
            left = Unary(token.upper, self._parse_expression(25))
        elif token.upper in {"+", "-", "~"}:
            left = Unary(token.upper, self._parse_expression(65))
        elif token.upper == "CASE":
            left = self._parse_case()
        elif token.value == "(":
            # In expression context, only a query that starts immediately
            # after this parenthesis is a scalar subquery.  Looking through
            # another opening parenthesis would misclassify expressions such
            # as ``((SELECT 1) = 1)`` as one parenthesized query.
            if self._starts_query(unwrap_parentheses=False):
                left = SubqueryExpression(self._parse_statement())
            else:
                left = ParenthesizedNode(self._parse_expression())
            self._expect(")")
        elif token.value == "*":
            left = Star()
        elif token.kind == TokenKind.STRING:
            left = Literal(token.value, "string")
        elif token.kind in {TokenKind.NUMBER, TokenKind.PARAMETER} or token.upper in {"NULL", "TRUE", "FALSE"}:
            left = Literal(token.value, token.kind.value.lower())
        elif self._is_identifier(token):
            self.index -= 1
            identifier = self._parse_identifier(allow_star=True)
            if identifier.parts[-1] == "*":
                left = Star(Identifier(identifier.parts[:-1], identifier.quotes[:-1]))
            elif identifier.parts[-1].upper() == "CAST" and self._match("("):
                expression = self._parse_expression()
                self._expect("AS")
                data_type = self._parse_type_name()
                self._expect(")")
                left = Cast(expression, data_type)
            elif identifier.parts[-1].upper() == "EXTRACT" and self._match("("):
                part = self._parse_extract_part()
                self._expect("FROM")
                expression = self._parse_expression()
                self._expect(")")
                canonical_function = self._canonical_extract_function(part)
                if canonical_function:
                    left = Function(canonical_function, [expression])
                else:
                    left = Function(identifier, [Literal(part, "STRING"), expression])
            elif self._match("("):
                left = self._parse_function_call(identifier)
            else:
                left = ColumnReference(identifier.parts, quotes=identifier.quotes)
        else:
            self._error("Expected expression", token)

        left = self._parse_postfix(left)

        if self._match("OVER"):
            self._expect("(")
            partition_by, order_by = [], []
            if self._match("PARTITION"):
                self._expect("BY")
                partition_by = self._comma_list(self._parse_expression)
            if self._match("ORDER"):
                self._expect("BY")
                order_by = self._comma_list(self._parse_order_item)
            frame = self._parse_window_frame() if self._current().upper in {"ROWS", "RANGE"} else None
            self._expect(")")
            left = Window(left, partition_by, order_by, frame)

        while True:
            negated = self._current().upper == "NOT" and self._peek_token().upper in {"IN", "BETWEEN", "LIKE", "ILIKE", "REGEXP", "RLIKE"}
            operator = self._peek_token().upper if negated else (self._current().upper if self._current().kind == TokenKind.WORD else self._current().value)
            precedence = self.PRECEDENCE.get(operator)
            if precedence is None or precedence < minimum:
                break
            if negated:
                self._take()
            self._take()
            if operator == "BETWEEN":
                low = self._parse_expression(precedence + 1)
                self._expect("AND")
                left = Between(left, low, self._parse_expression(precedence + 1), negated)
            elif operator == "IN":
                self._expect("(")
                if self._starts_query():
                    query, values = self._parse_statement(), []
                else:
                    query, values = None, self._comma_list(self._parse_expression)
                self._expect(")")
                left = InPredicate(left, values, query, negated)
            elif operator == "IS":
                is_not = self._match("NOT")
                left = IsPredicate(left, self._parse_expression(precedence + 1), is_not)
            else:
                rendered_operator = f"NOT {operator}" if negated else operator
                left = self._make_binary(left, rendered_operator, self._parse_expression(precedence + 1))
        return left

    def _parse_window_frame(self):
        unit = self._take().upper
        between = self._match("BETWEEN")
        start = self._parse_window_frame_bound()
        end = None
        if between:
            self._expect("AND")
            end = self._parse_window_frame_bound()
        if start.kind == "UNBOUNDED FOLLOWING":
            self._error("Window frame cannot start with UNBOUNDED FOLLOWING")
        if end is not None and end.kind == "UNBOUNDED PRECEDING":
            self._error("Window frame cannot end with UNBOUNDED PRECEDING")
        return WindowFrame(unit, start, end)

    def _parse_window_frame_bound(self):
        if self._match("CURRENT"):
            self._expect("ROW")
            return WindowFrameBound("CURRENT ROW")
        unbounded = self._match("UNBOUNDED")
        offset = None if unbounded else self._parse_expression(self.PRECEDENCE["AND"] + 1)
        if self._current().upper not in {"PRECEDING", "FOLLOWING"}:
            self._error("Expected PRECEDING or FOLLOWING in window frame")
        direction = self._take().upper
        return WindowFrameBound(f"UNBOUNDED {direction}" if unbounded else direction, offset)

    def _parse_function_call(self, identifier):
        """Parse a function call after its opening parenthesis."""
        distinct = self._match("DISTINCT")
        arguments = [] if self._at(")") else self._comma_list(self._parse_expression)
        self._expect(")")
        return Function(identifier, arguments, distinct)

    def _make_binary(self, left, operator, right):
        return Binary(left, operator, right)

    def _parse_postfix(self, expression):
        """Dialect extension point for postfix syntax such as PostgreSQL casts."""
        return expression

    def _parse_case(self):
        operand = None if self._current().upper == "WHEN" else self._parse_expression()
        branches = []
        while self._match("WHEN"):
            condition = self._parse_expression()
            self._expect("THEN")
            branches.append(CaseWhen(condition, self._parse_expression()))
        default = self._parse_expression() if self._match("ELSE") else None
        self._expect("END")
        return Case(operand, branches, default)

    def _parse_type_name(self):
        token = self._take()
        if not self._is_identifier(token):
            self._error("Expected data type", token)
        parts = [token.value]
        if self._match("("):
            parameters = []
            while not self._at(")"):
                parameters.append(self._take().value)
            self._expect(")")
            parts.append("(" + "".join(parameters) + ")")
        # Multi-word types are allowed (e.g. ``DOUBLE PRECISION`` and
        # ``TIMESTAMP WITHOUT TIME ZONE``), but ``AS`` starts a select-item
        # alias after PostgreSQL's postfix cast syntax and must not be
        # consumed as part of the type name.
        type_terminators = (
            self.CLAUSES
            | set(self.PRECEDENCE)
            | {
                "AS", "END", "WHEN", "THEN", "ELSE",
                "AND", "OR", "NOT", "IS", "IN", "BETWEEN",
                "ASC", "DESC", "NULLS", "FILTER", "OVER",
                "ROWS", "RANGE", "PRECEDING", "FOLLOWING",
            }
        )
        while self._is_identifier(self._current()) and self._current().upper not in type_terminators:
            parts.append(" " + self._take().value)
        return "".join(parts)

    def _parse_extract_part(self):
        token = self._take()
        if token.kind == TokenKind.STRING:
            return str(token.value).strip("'\"").upper()
        if not self._is_identifier(token):
            self._error("Expected EXTRACT field", token)
        return token.value.upper()

    def _canonical_extract_function(self, part: str):
        return {
            "YEAR": "YEAR",
            "MONTH": "MONTH",
            "DAY": "DAY",
            "HOUR": "HOUR",
            "MINUTE": "MINUTE",
            "SECOND": "SECOND",
            "DOY": "DAYOFYEAR",
            "DAYOFYEAR": "DAYOFYEAR",
        }.get(str(part or "").upper())

    def _parse_parenthesized_query(self):
        self._expect("(")
        query = self._parse_statement()
        self._expect(")")
        return query

    def _starts_query(self, offset=0, *, unwrap_parentheses=True):
        while unwrap_parentheses and self._peek_token(offset).value == "(":
            offset += 1
        token = self._peek_token(offset).upper
        return token in {"SELECT", "WITH"} or (
            self.supports_values and token == "VALUES"
        )

    def _parse_identifier(self, allow_star=False):
        parts, quotes = [], []
        token = self._take()
        if not self._is_identifier(token):
            self._error("Expected identifier", token)
        parts.append(token.value)
        quotes.append(token.quote)
        while self._match("."):
            token = self._take()
            if allow_star and token.value == "*":
                parts.append("*")
                quotes.append(None)
                break
            if not self._is_identifier(token):
                self._error("Expected identifier after '.'", token)
            parts.append(token.value)
            quotes.append(token.quote)
        return Identifier(parts, quotes)

    def _comma_list(self, callback):
        values = [callback()]
        while self._match(","):
            values.append(callback())
        return values

    def _is_identifier(self, token):
        return token.kind in {TokenKind.WORD, TokenKind.QUOTED_IDENTIFIER}

    def _current(self):
        return self.tokens[self.index]

    def _peek_token(self, offset=1):
        return self.tokens[min(self.index + offset, len(self.tokens) - 1)]

    def _take(self):
        token = self._current()
        self.index += 1
        return token

    def _at(self, value):
        return self._current().kind == value if isinstance(value, TokenKind) else self._current().value == value or self._current().upper == value

    def _match(self, value):
        if self._at(value):
            self.index += 1
            return True
        return False

    def _expect(self, value):
        if not self._match(value):
            self._error(f"Expected {value!r}")
        return self.tokens[self.index - 1]

    def _error(self, message, token=None):
        token = token or self._current()
        raise SQLParseError(message, line=token.line, column=token.column, token=token.value)
