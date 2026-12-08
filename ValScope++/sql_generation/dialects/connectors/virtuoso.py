"""Virtuoso ODBC connector."""

from .base import DialectConnector
from ..text_policy import normalize_utf8_charset


class VirtuosoConnector(DialectConnector):
    name = "VIRTUOSO"

    def prepare_statement(self, statement: str) -> str:
        # Virtuoso's ODBC driver rejects SQL statement terminators.
        normalized = statement.rstrip()
        while normalized.endswith(";"):
            normalized = normalized[:-1].rstrip()
        return normalized

    def connect_once(self, db_config, *, connect_database, autocommit, purpose):
        try:
            import pyodbc
        except ImportError as exc:
            raise RuntimeError("Virtuoso requires pyodbc and an OpenLink Virtuoso ODBC driver") from exc

        dsn = db_config.get("dsn")
        charset = normalize_utf8_charset(db_config.get("charset"), self.name)
        odbc_charset = "UTF-8" if charset == "UTF8" else charset
        if dsn:
            connection_string = (
                f"DSN={dsn};UID={db_config.get('user', 'dba')};"
                f"PWD={db_config.get('password') or 'dba'};CHARSET={odbc_charset}"
            )
        else:
            driver = db_config.get("odbc_driver", "Virtuoso (Open Source)")
            connection_string = (
                f"DRIVER={{{driver}}};HOST={db_config.get('host', '127.0.0.1')}:"
                f"{int(db_config.get('port', 1111))};UID={db_config.get('user', 'dba')};"
                f"PWD={db_config.get('password') or 'dba'};CHARSET={odbc_charset}"
            )
        return pyodbc.connect(
            connection_string,
            autocommit=autocommit,
            timeout=int(db_config.get("connect_timeout", 10)),
        )
