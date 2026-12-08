"""SQLite dialect definition."""

from ..base import Dialect
from ..capabilities import DialectCapabilities
from ..functions.sqlite import SQLiteFunctionMapper
from ..renderers.sqlite import SQLiteRenderer
from ..rewriters.sqlite import SQLiteRewriter
from ..connectors.sqlite import SQLiteConnector


class SQLiteDialect(Dialect):
    def __init__(self):
        from ..parsing.parsers.sqlite import SQLiteParser

        unsupported = {
            "STD", "STDDEV", "STDDEV_POP", "STDDEV_SAMP", "VARIANCE", "VAR_POP", "VAR_SAMP",
            "BIT_AND", "BIT_OR", "BIT_XOR", "MD5", "SHA1", "SHA2", "STR_TO_DATE",
            "REVERSE", "REGEXP_INSTR", "REGEXP_SUBSTR",
        }
        super().__init__(
            name="SQLITE",
            parser=SQLiteParser(),
            renderer=SQLiteRenderer(),
            rewriter=SQLiteRewriter(),
            functions=SQLiteFunctionMapper(),
            connector=SQLiteConnector(),
            capabilities=DialectCapabilities(
                generation_syntax={"join_using", "natural_join"},
                supports_foreign_keys=True,
                supports_subqueries_in_join=True,
                supports_subqueries_in_join_condition=True,
                supports_quantified_subqueries=False,
                supports_share_lock_mode=False,
                supports_except_operator=True,
                supports_intersect_operator=True,
                supports_ordered_set_left_operand=False,
                supports_native_json=False,
                supports_math_equivalence_transformations=True,
                unsupported_functions=unsupported,
            ),
        )
