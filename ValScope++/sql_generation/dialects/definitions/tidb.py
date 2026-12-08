"""TiDB dialect definition."""

from ..base import Dialect
from ..capabilities import DialectCapabilities
from ..renderers.tidb import TiDBRenderer
from ..rewriters.tidb import TiDBRewriter
from ..functions.tidb import TiDBFunctionMapper
from ..connectors.tidb import TiDBConnector


class TiDBDialect(Dialect):
    def __init__(self):
        from ..parsing.parsers.tidb import TiDBParser

        super().__init__(
            name="TIDB",
            renderer=TiDBRenderer(),
            rewriter=TiDBRewriter(),
            capabilities=DialectCapabilities(
                # TiDB supports temporary tables, but not
                # CREATE [TEMPORARY] TABLE ... AS SELECT.
                supports_temporary_table_as=False,
                # TiDB rejects predicates such as IN/EXISTS subqueries in JOIN ON:
                # "ON condition doesn't support subqueries yet".
                supports_subqueries_in_join_condition=False,
                supports_lateral_derived=True,
                # TiDB 8.5 rejects LEFT JOIN LATERAL (error 3809).
                lateral_join_types={"INNER", "CROSS"},
                generation_syntax={"join_using", "natural_join"},
                supports_share_lock_mode=False,
                supports_except_operator=True,
                supports_intersect_operator=True,
                unsupported_functions={"JSON_VALUE", "ST_*"},
            ),
            parser=TiDBParser(),
            functions=TiDBFunctionMapper(),
            connector=TiDBConnector(),
        )

