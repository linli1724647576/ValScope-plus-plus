"""Vitess SQL parser."""

from ..parser import SQLParser


class VitessParser(SQLParser):
    """Parser for the MySQL-compatible SQL accepted by VTGate."""

    PRECEDENCE = {**SQLParser.PRECEDENCE, "RLIKE": 30, "DIV": 60}
    supports_comma_limit = True

    def __init__(self):
        super().__init__(identifier_quotes=("`", '"'))
