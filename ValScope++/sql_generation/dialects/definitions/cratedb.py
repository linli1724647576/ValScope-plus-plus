"""CrateDB dialect definition."""

from ..base import Dialect
from ..capabilities import DialectCapabilities
from ..connectors.cratedb import CrateDBConnector
from ..functions.cratedb import CrateDBFunctionMapper
from ..renderers.cratedb import CrateDBRenderer
from ..rewriters.cratedb import CrateDBRewriter


class CrateDBDialect(Dialect):
    def __init__(self):
        from ..parsing.parsers.cratedb import CrateDBParser

        super().__init__(
            name="CRATEDB",
            renderer=CrateDBRenderer(),
            rewriter=CrateDBRewriter(),
            capabilities=DialectCapabilities(
                supports_temporary_table_as=False,
                supports_subqueries_in_join_condition=False,
                generation_syntax={"join_using", "values_source", "offset_fetch", "group_by_all"},
                supports_foreign_keys=False,
                supports_native_json=False,
                supports_ordered_set_left_operand=False,
                # CrateDB 6.4 does not implement these set operators.
                # Keeping them disabled prevents generation of SQL that the
                # server will reject (the generator will skip/fallback).
                supports_except_operator=False,
                supports_intersect_operator=False,
                unsupported_functions={
                    "BIT_AND", "BIT_OR", "BIT_XOR", "COLLECT_SET",
                    "COLLECTION_SUM", "STR_TO_DATE", "TIMEDIFF", "TIME",
                    "SUM_DISTINCT",
                    "NTILE",
                    "SHA2",
                    "DATE_ADD", "ADDDATE", "DATE_SUB", "SUBDATE", "TIMESTAMPDIFF",
                    "GROUP_CONCAT", "JSON_ARRAYAGG", "JSON_OBJECTAGG",
                    "SUBSTRING_INDEX", "QUOTE", "JSON_ARRAY", "JSON_OBJECT",
                    "JSON_EXTRACT", "JSON_VALUE", "JSON_SET", "JSON_INSERT",
                    "JSON_REPLACE", "JSON_REMOVE", "CUME_DIST", "PERCENT_RANK",
                    "REGEXP_SUBSTR",
                },
            ),
            parser=CrateDBParser(),
            functions=CrateDBFunctionMapper(),
            connector=CrateDBConnector(),
        )

    def requires_database_reconnect(self) -> bool:
        return False

    def normalize_generated_type(self, data_type, category):
        normalized = self.renderer.normalize_storage_type(data_type)
        return normalized, self.renderer.category_for_type(normalized, category)
