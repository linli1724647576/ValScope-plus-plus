"""SQLite grammar producing the shared project AST."""

from ..parser import SQLParser


class SQLiteParser(SQLParser):
    """Independent parser for the SQLite syntax used by RIFT."""

    PRECEDENCE = {
        **SQLParser.PRECEDENCE,
        "GLOB": 30,
        "MATCH": 30,
    }

    supports_join_using = True
    supports_natural_join = True

    def __init__(self):
        # SQLite accepts double quotes and backticks for identifiers.
        super().__init__(identifier_quotes=('"', '`'))
