"""AliSQL dialect definition."""

from ..base import Dialect
from ..capabilities import DialectCapabilities
from ..connectors.alisql import AliSQLConnector
from ..functions.alisql import AliSQLFunctionMapper
from ..renderers.alisql import AliSQLRenderer
from ..rewriters.alisql import AliSQLRewriter


class AliSQLDialect(Dialect):
    def __init__(self):
        from ..parsing.parsers.alisql import AliSQLParser

        super().__init__(
            name="ALISQL",
            parser=AliSQLParser(),
            renderer=AliSQLRenderer(),
            rewriter=AliSQLRewriter(),
            functions=AliSQLFunctionMapper(),
            connector=AliSQLConnector(),
            capabilities=DialectCapabilities(
                supports_lateral_derived=True,
                generation_syntax={"join_using", "natural_join"},
                supports_share_lock_mode=True,
                # Set operations require the MySQL 8.0.31+ compatible engine.
                supports_except_operator=True,
                supports_intersect_operator=True,
                unsupported_functions={"ST_IsValidDetail", "ST_Buffer_Strategy"},
            ),
        )
