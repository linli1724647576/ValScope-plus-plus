"""MariaDB grammar definition."""

from ..parser import SQLParser


class MariaDBParser(SQLParser):
    """Independent parser for MariaDB syntax."""

    SET_OPERATION_PRECEDENCE = {**SQLParser.SET_OPERATION_PRECEDENCE, "INTERSECT": 20}
    PRECEDENCE = {**SQLParser.PRECEDENCE, "RLIKE": 30, "DIV": 60}
    supports_comma_limit = True

    def __init__(self):
        super().__init__(identifier_quotes=('`', '"'))
