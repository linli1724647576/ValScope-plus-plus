"""Percona dialect definition."""

from ..base import Dialect
from ..capabilities import DialectCapabilities
from ..renderers.percona import PerconaRenderer
from ..rewriters.percona import PerconaRewriter
from ..functions.percona import PerconaFunctionMapper
from ..connectors.percona import PerconaConnector


class PerconaDialect(Dialect):
    def __init__(self):
        from ..parsing.parsers.percona import PerconaParser

        super().__init__(
            name="PERCONA",
            renderer=PerconaRenderer(),
            rewriter=PerconaRewriter(),
            capabilities=DialectCapabilities(
                supports_lateral_derived=True,
                generation_syntax={"join_using", "natural_join"},
                supports_share_lock_mode=True,
                # Set operations require the MySQL 8.0.31+ compatible engine.
                supports_except_operator=True,
                supports_intersect_operator=True,
                unsupported_functions={"ST_IsValidDetail"},
            ),
            parser=PerconaParser(),
            functions=PerconaFunctionMapper(),
            connector=PerconaConnector(),
        )

