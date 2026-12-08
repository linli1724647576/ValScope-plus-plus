"""MySQL grammar definition."""

from ast_nodes.sql_syntax_nodes import Function, Literal

from ..parser import SQLParser


class MySQLParser(SQLParser):
    """Parser for MySQL syntax."""

    SET_OPERATION_PRECEDENCE = {**SQLParser.SET_OPERATION_PRECEDENCE, "INTERSECT": 20}
    PRECEDENCE = {**SQLParser.PRECEDENCE, "RLIKE": 30, "DIV": 60}
    supports_comma_limit = True
    supports_lateral_relations = True

    def _parse_relation(self):
        # MySQL's explicit LATERAL keyword applies only to derived tables,
        # not ordinary tables or PostgreSQL-style table functions.
        if self._at("LATERAL") and self.tokens[self.index + 1].value != "(":
            self._error("MySQL LATERAL requires a derived table")
        return super()._parse_relation()

    supports_join_using = True
    supports_natural_join = True

    def __init__(self):
        super().__init__(identifier_quotes=('`', '"'))

    def _parse_function_call(self, identifier):
        if identifier.parts[-1].upper() != "CONVERT":
            return super()._parse_function_call(identifier)

        expression = self._parse_expression()
        if not self._match("USING"):
            arguments = [expression]
            while self._match(","):
                arguments.append(self._parse_expression())
            self._expect(")")
            return Function(identifier, arguments)

        charset = self._parse_identifier()
        self._expect(")")
        node = Function(identifier, [expression, Literal(charset.to_sql(), "STRING")])
        node.metadata["convert_using"] = True
        return node
