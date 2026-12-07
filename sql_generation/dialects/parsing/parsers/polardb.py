"""PolarDB-X grammar definition."""

from ..parser import SQLParser


class PolarDBParser(SQLParser):
    """Independent parser for PolarDB-X syntax."""

    PRECEDENCE = {**SQLParser.PRECEDENCE, "RLIKE": 30, "DIV": 60}
    supports_comma_limit = True

    def __init__(self):
        super().__init__(identifier_quotes=('`', '"'))
