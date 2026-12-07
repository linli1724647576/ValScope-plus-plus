"""Percona Server grammar definition."""

from ..parser import SQLParser


class PerconaParser(SQLParser):
    """Independent parser for Percona Server syntax."""

    SET_OPERATION_PRECEDENCE = {**SQLParser.SET_OPERATION_PRECEDENCE, "INTERSECT": 20}
    PRECEDENCE = {**SQLParser.PRECEDENCE, "RLIKE": 30, "DIV": 60}
    supports_comma_limit = True

    supports_lateral_relations = True
    supports_join_using = True
    supports_natural_join = True

    def _parse_relation(self):
        if self._at("LATERAL") and self.tokens[self.index + 1].value != "(":
            self._error("LATERAL requires a derived table")
        return super()._parse_relation()

    def __init__(self):
        super().__init__(identifier_quotes=('`', '"'))
