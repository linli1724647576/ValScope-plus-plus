"""Virtuoso SQL parser."""

from ..parser import SQLParser


class VirtuosoParser(SQLParser):
    """Parse Virtuoso's SQL/ODBC surface into the shared AST."""

    PRECEDENCE = {**SQLParser.PRECEDENCE, "RLIKE": 30, "IREGEXP": 30}

    supports_join_using = True

    def __init__(self):
        super().__init__(identifier_quotes=('"',))

    def _parse_select_modifier(self):
        distinct = self._match("DISTINCT")
        metadata = {}
        if self._match("TOP"):
            first = self._parse_expression(70)
            if self._match(","):
                metadata["virtuoso_top"] = (first, self._parse_expression(70))
            else:
                metadata["virtuoso_top"] = (None, first)
        return distinct, metadata
