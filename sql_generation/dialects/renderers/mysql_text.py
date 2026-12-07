"""Shared text-policy rendering for MySQL-protocol dialects."""

from ..text_policy import resolve_mysql_text_policy


class MySQLTextPolicyRendererMixin:
    def _text_policy(self):
        return resolve_mysql_text_policy(
            getattr(self, "db_config", None),
            getattr(self, "name", "MYSQL"),
        )

    def create_database_sql(self, db_name: str) -> str:
        options = self._text_policy().database_options_sql
        suffix = f" {options}" if options else ""
        return f"CREATE DATABASE IF NOT EXISTS {db_name}{suffix};"

    def create_table_options_sql(self) -> str:
        return self._text_policy().table_options_sql
