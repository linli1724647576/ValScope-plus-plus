"""MySQL dialect definition."""

from ..base import Dialect
from ..capabilities import DialectCapabilities
from ..renderers.mysql import MySQLRenderer
from ..rewriters.mysql import MySQLRewriter
from ..functions.mysql import MySQLFunctionMapper
from ..connectors.mysql import MySQLConnector


class MySQLDialect(Dialect):
    def __init__(self):
        from ..parsing.parsers.mysql import MySQLParser

        super().__init__(
            name="MYSQL",
            renderer=MySQLRenderer(),
            rewriter=MySQLRewriter(),
            capabilities=DialectCapabilities(
                supports_lateral_derived=True,
                generation_syntax={"join_using", "natural_join"},
                supports_share_lock_mode=True,
                # Supported by MySQL 8.0.31 and later.
                supports_except_operator=True,
                supports_intersect_operator=True,
                unsupported_functions={"ST_IsValidDetail", "ST_Buffer_Strategy"},
            ),
            parser=MySQLParser(),
            functions=MySQLFunctionMapper(),
            connector=MySQLConnector(),
        )

