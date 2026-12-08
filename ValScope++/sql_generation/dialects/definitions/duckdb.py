"""DuckDB dialect definition."""

from ..base import Dialect
from ..capabilities import DialectCapabilities
from ..functions.duckdb import DuckDBFunctionMapper
from ..renderers.duckdb import DuckDBRenderer
from ..rewriters.duckdb import DuckDBRewriter
from ..connectors.duckdb import DuckDBConnector

class DuckDBDialect(Dialect):
    def __init__(self):
        from ..parsing.parsers.duckdb import DuckDBParser
        unsupported = {"SHA2","STR_TO_DATE","JSON_SET","JSON_INSERT","JSON_REPLACE","JSON_REMOVE","REGEXP_INSTR"}
        super().__init__(name="DUCKDB", parser=DuckDBParser(), renderer=DuckDBRenderer(), rewriter=DuckDBRewriter(),
            functions=DuckDBFunctionMapper(), connector=DuckDBConnector(), capabilities=DialectCapabilities(
                unsupported_functions=unsupported, supports_lateral_derived=True,
                table_functions={"GENERATE_SERIES"},
                generation_syntax={
                    "values_source", "join_using", "natural_join", "semi_anti_join",
                    "offset_fetch", "group_by_all", "order_by_all",
                },
            ))
