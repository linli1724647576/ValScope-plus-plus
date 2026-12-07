"""MonetDB dialect definition."""

from ..base import Dialect
from ..capabilities import DialectCapabilities
from ..functions.monetdb import MonetDBFunctionMapper
from ..renderers.monetdb import MonetDBRenderer
from ..rewriters.monetdb import MonetDBRewriter
from ..connectors.monetdb import MonetDBConnector


class MonetDBDialect(Dialect):
    def __init__(self):
        from ..parsing.parsers.monetdb import MonetDBParser

        super().__init__(
            name="MONETDB",
            renderer=MonetDBRenderer(),
            rewriter=MonetDBRewriter(),
            capabilities=DialectCapabilities(
                supports_foreign_keys=True,
                supports_share_lock_mode=False,
                supports_native_json=False,
                unsupported_functions={
                    "ST_*",
                    "BIT_AND",
                    "BIT_OR",
                    "BIT_XOR",
                    "JSON_ARRAYAGG",
                    "JSON_OBJECTAGG",
                    "DATE_FORMAT",
                    "STR_TO_DATE",
                    "DATE_ADD",
                    "DATE_SUB",
                    "ADDDATE",
                    "SUBDATE",
                    "TIMEDIFF",
                    "SHA1",
                    "SHA2",
                    "POINT",
                },
            ),
            parser=MonetDBParser(),
            functions=MonetDBFunctionMapper(),
            connector=MonetDBConnector(),
        )
