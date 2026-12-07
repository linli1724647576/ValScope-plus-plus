"""Dialect object composed from capabilities, renderer, and rewriter."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Iterable

from .capabilities import DialectCapabilities
from .renderers.base import DialectRenderer
from .rewriters.base import DialectRewriter


@dataclass
class Dialect:
    name: str
    renderer: DialectRenderer
    rewriter: DialectRewriter
    capabilities: DialectCapabilities
    connector: object | None = None
    parser: object | None = None
    functions: object | None = None
    db_config: dict = field(default_factory=dict, repr=False)

    def __post_init__(self):
        self.renderer.dialect = self
        self.renderer.db_config = self.db_config
        self.rewriter.dialect = self
        if self.connector is not None:
            self.connector.dialect = self
        if self.functions is None:
            from .functions.base import DialectFunctionMapper

            self.functions = DialectFunctionMapper()
        if self.parser is None:
            from .parsing.parser import SQLParser

            identifier_quotes = ('"',) if self.name.upper() in {"POSTGRESQL", "CRATEDB"} else ('`', '"')
            self.parser = SQLParser(identifier_quotes=identifier_quotes)

    def configure(self, db_config: dict | None):
        """Attach the runtime database policy used by rendering and connecting."""
        from .text_policy import validate_text_policy

        self.db_config = dict(db_config or {})
        validate_text_policy(self.name, self.db_config)
        self.renderer.db_config = self.db_config
        return self

    def parse(self, sql: str):
        return self.parser.parse(sql)

    def parse_one(self, sql: str):
        return self.parser.parse_one(sql)

    def render(self, node) -> str:
        return self.renderer.render_node(self.rewriter.rewrite(node))

    def rewrite(self, node):
        return self.rewriter.rewrite(node)

    def connect(self, db_config, **kwargs):
        if self.connector is None:
            raise RuntimeError(f"{self.name} does not define a database connector")
        self.configure(db_config)
        return self.connector.connect(db_config, **kwargs)

    def prepare_statement(self, statement: str) -> str:
        if self.connector is None:
            return statement
        return self.connector.prepare_statement(statement)

    def get_explain_sql(self, statement: str) -> str:
        return self.renderer.explain_sql(self.prepare_statement(statement))

    def get_create_database_sql(self, db_name: str) -> str:
        return self.renderer.create_database_sql(db_name)

    def get_use_database_sql(self, db_name: str) -> str:
        return self.renderer.use_database_sql(db_name)

    def get_drop_database_sql(self, db_name: str) -> str:
        return self.renderer.drop_database_sql(db_name)

    def get_column_definition(
        self,
        col_name: str,
        data_type: str,
        nullable: bool,
        is_primary_key: bool = False,
    ) -> str:
        return self.renderer.column_definition(col_name, data_type, nullable, is_primary_key)

    def get_primary_key_constraint(self, primary_key: str) -> str:
        return self.renderer.primary_key_constraint(primary_key)

    def get_create_table_options_sql(self) -> str:
        return self.renderer.create_table_options_sql()

    def get_datetime_literal(
        self,
        year: int,
        month: int,
        day: int,
        hour: int = 0,
        minute: int = 0,
        second: int = 0,
    ) -> str:
        return self.renderer.datetime_literal(year, month, day, hour, minute, second)

    def get_function_name(self, function_name: str) -> str:
        return self.renderer.function_name(function_name)

    def get_literal_representation(self, value: str, data_type: str) -> str:
        return self.renderer.literal(value, data_type)

    def normalize_generated_type(
        self,
        data_type: str | None,
        category: str | None,
    ) -> tuple[str | None, str | None]:
        """Return the type exposed by a generated expression in this dialect."""
        return data_type, category

    def get_create_index_sql(
        self,
        table_name: str,
        index_name: str,
        columns: Iterable[str],
        is_unique: bool = False,
    ) -> str:
        return self.renderer.create_index_sql(table_name, index_name, columns, is_unique)

    def get_insert_values_sql(self, table_name: str, columns, rows) -> str:
        return self.renderer.insert_values_sql(table_name, columns, rows)

    def get_session_settings_sql(self) -> str:
        return self.renderer.session_settings_sql()

    def requires_database_reconnect(self) -> bool:
        """Return whether switching databases requires a new connection."""
        return False

    def get_maintenance_database_name(self, target_database: str) -> str:
        """Database to connect to while creating/dropping target databases."""
        return target_database

    def is_database_management_statement(self, statement: str) -> bool:
        """Return whether a statement should run on the maintenance connection."""
        return False

    def supports_foreign_keys(self) -> bool:
        return self.capabilities.supports_foreign_keys

    def supports_cte(self) -> bool:
        return self.capabilities.supports_cte

    def supports_subqueries_in_join(self) -> bool:
        return self.capabilities.supports_subqueries_in_join

    def supports_subqueries_in_join_condition(self) -> bool:
        return self.capabilities.supports_subqueries_in_join_condition

    def supports_quantified_subqueries(self) -> bool:
        return self.capabilities.supports_quantified_subqueries

    def supports_lateral_derived(self) -> bool:
        return self.capabilities.supports_lateral_derived

    def supports_lateral_join_type(self, kind: str) -> bool:
        return self.supports_lateral_derived() and kind.upper() in self.capabilities.lateral_join_types

    def supported_table_functions(self):
        return frozenset(self.capabilities.table_functions)

    def supports_generation_syntax(self, syntax: str) -> bool:
        return syntax in self.capabilities.generation_syntax

    def supports_share_lock_mode(self) -> bool:
        return self.capabilities.supports_share_lock_mode

    def supports_union_operator(self) -> bool:
        return self.capabilities.supports_union_operator

    def supports_ordered_set_left_operand(self) -> bool:
        return self.capabilities.supports_ordered_set_left_operand

    def supports_except_operator(self) -> bool:
        return self.capabilities.supports_except_operator

    def supports_intersect_operator(self) -> bool:
        return self.capabilities.supports_intersect_operator

    def supports_native_json(self) -> bool:
        return self.capabilities.supports_native_json

    def supports_math_equivalence_transformations(self) -> bool:
        return self.capabilities.supports_math_equivalence_transformations
