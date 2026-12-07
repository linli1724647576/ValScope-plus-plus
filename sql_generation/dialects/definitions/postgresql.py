"""PostgreSQL dialect definition."""

from ..base import Dialect
from ..capabilities import DialectCapabilities
from ..renderers.postgres import PostgreSQLRenderer
from ..rewriters.postgres import PostgreSQLRewriter
from ..functions.postgresql import PostgreSQLFunctionMapper
from ..connectors.postgresql import PostgreSQLConnector


class PostgreSQLDialect(Dialect):
    def __init__(self):
        from ..parsing.parsers.postgresql import PostgreSQLParser

        super().__init__(
            name="POSTGRESQL",
            renderer=PostgreSQLRenderer(),
            rewriter=PostgreSQLRewriter(),
            capabilities=DialectCapabilities(
                supports_lateral_derived=True, table_functions={"GENERATE_SERIES"},
                generation_syntax={"join_using", "natural_join", "values_source", "offset_fetch"},
            ),
            parser=PostgreSQLParser(),
            functions=PostgreSQLFunctionMapper(),
            connector=PostgreSQLConnector(),
        )

    def requires_database_reconnect(self) -> bool:
        return True

    def get_maintenance_database_name(self, target_database: str) -> str:
        return "postgres"

    def is_database_management_statement(self, statement: str) -> bool:
        normalized = _strip_leading_sql_comments(statement).strip().upper()
        return normalized.startswith((
            "SELECT PG_TERMINATE_BACKEND",
            "DROP DATABASE",
            "CREATE DATABASE",
        ))


def _strip_leading_sql_comments(statement: str) -> str:
    text = statement.lstrip()
    while text.startswith("--"):
        newline = text.find("\n")
        if newline < 0:
            return ""
        text = text[newline + 1 :].lstrip()
    return text

