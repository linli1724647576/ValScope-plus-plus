"""OpenLink Virtuoso dialect definition."""

from ..base import Dialect
from ..capabilities import DialectCapabilities
from ..connectors.virtuoso import VirtuosoConnector
from ..functions.virtuoso import VirtuosoFunctionMapper
from ..renderers.virtuoso import VirtuosoRenderer
from ..rewriters.virtuoso import VirtuosoRewriter


class VirtuosoDialect(Dialect):
    def __init__(self):
        from ..parsing.parsers.virtuoso import VirtuosoParser

        unsupported = {
            "JSON_ARRAY", "JSON_OBJECT", "JSON_EXTRACT", "JSON_VALUE",
            "JSON_SET", "JSON_INSERT", "JSON_REPLACE", "JSON_REMOVE",
            "JSON_ARRAYAGG", "JSON_OBJECTAGG", "BIT_AND", "BIT_OR", "BIT_XOR",
            "SHA1", "SHA2", "REGEXP_INSTR", "REGEXP_SUBSTR", "TIME", "DIV",
            "VERSION", "DATABASE", "SCHEMA", "CURRENT_SCHEMA", "CURRENT_CATALOG",
            "DATE_FORMAT", "TIMEDIFF", "TIMESTAMPDIFF", "REVERSE", "CONCAT_WS",
            "GROUP_CONCAT", "SUBSTRING_INDEX",
            "ROW_NUMBER", "RANK", "DENSE_RANK", "NTILE", "CUME_DIST",
            "PERCENT_RANK", "LAG", "LEAD", "NTH_VALUE", "FIRST_VALUE", "LAST_VALUE",
        }
        super().__init__(
            name="VIRTUOSO",
            renderer=VirtuosoRenderer(),
            rewriter=VirtuosoRewriter(),
            capabilities=DialectCapabilities(
                supports_temporary_table_as=False,
                generation_syntax={"join_using"},
                supports_cte=False,
                supports_share_lock_mode=False,
                supports_ordered_set_left_operand=False,
                supports_native_json=False,
                unsupported_functions=unsupported,
            ),
            parser=VirtuosoParser(),
            functions=VirtuosoFunctionMapper(),
            connector=VirtuosoConnector(),
        )
