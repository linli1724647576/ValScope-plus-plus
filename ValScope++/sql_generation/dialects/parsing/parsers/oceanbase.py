"""OceanBase grammar definition."""

from ..parser import SQLParser


class OceanBaseParser(SQLParser):
    """Independent parser for OceanBase MySQL mode."""

    PRECEDENCE = {**SQLParser.PRECEDENCE, "RLIKE": 30, "DIV": 60}
    supports_comma_limit = True

    def __init__(self):
        super().__init__(identifier_quotes=('`', '"'))
