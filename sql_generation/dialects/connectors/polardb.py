"""Independent PolarDB-X connector."""

from contextlib import contextmanager
import re

from .base import DialectConnector
from .mysql_protocol import connect_mysql_protocol


class PolarDBResultDecodeError(ConnectionError):
    """A result could not be consumed; its wire session must be discarded."""


class PolarDBConnector(DialectConnector):
    name = "POLARDB"

    def is_connection_error(self, error):
        from pipeline.container_recovery import is_recoverable_connection_error
        return (isinstance(error, ConnectionError)
                or "packet sequence number wrong" in str(error).lower()
                or is_recoverable_connection_error(error))

    def connection_closed(self, conn):
        return not getattr(conn, "open", True)

    @contextmanager
    def query_cursor(self, conn):
        cursor = conn.cursor()
        try:
            yield cursor
        except (UnicodeDecodeError, ValueError) as error:
            # Incorrect UNION metadata can make PyMySQL decode BLOB bytes as
            # a number. Unread result packets remain on the wire. Close before
            # cursor.close() can drain them and obscure the original exception.
            self.close_connection(conn)
            raise PolarDBResultDecodeError(
                f"{type(error).__name__} while reading PolarDB result: {error}") from error
        finally:
            if not self.connection_closed(conn):
                cursor.close()

    def restore_session_statements(self, schema, statements):
        # Reconnect to the existing database; never replay DDL or INSERTs.
        restore = []
        for sql in schema:
            if re.search(r"\bTEMPORARY\b", sql, re.IGNORECASE):
                raise ValueError("Cannot restore a round containing temporary objects")
            if re.match(r"\s*(SET|USE)\b", sql, re.IGNORECASE):
                restore.append(sql)
        for sql in statements:
            if not re.match(r"\s*(SET|USE)\b", sql, re.IGNORECASE):
                raise ValueError("Cannot safely replay non-session statements in queries.sql")
            restore.append(sql)
        normalized = []
        for sql in restore:
            legacy = re.fullmatch(
                r"\s*SET\s+GLOBAL\s+(sort_buffer_size|read_rnd_buffer_size)\s*=\s*([0-9\s()+*/-]+)\s*;?\s*",
                sql, flags=re.IGNORECASE)
            if legacy:
                sql = f"SET SESSION {legacy[1]} = {legacy[2].rstrip()}"
            if (re.search(r"(?<!@)@(?!@)", sql)
                    or re.search(r"\b(GLOBAL|PERSIST|TRANSACTION)\b", sql, re.IGNORECASE)
                    or re.search(r"\b(SELECT|RAND|UUID|NOW|CURRENT_TIMESTAMP)\b", sql, re.IGNORECASE)):
                raise ValueError("Cannot safely restore dynamic or global session settings")
            normalized.append(sql)
        return tuple(normalized)

    def connection_diagnostics(self, db_config):
        from pipeline.container_recovery import get_container_diagnostics
        return get_container_diagnostics(db_config, log_lines=120)

    def connect_once(self, db_config, *, connect_database, autocommit, purpose):
        return connect_mysql_protocol(
            db_config,
            connect_database=connect_database,
            autocommit=autocommit,
            purpose=purpose,
            default_port=8527,
            default_user="polardbx_root",
            default_password="123456",
        )
