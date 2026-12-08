"""Independent MySQL connector."""

import re

from .base import DialectConnector
from .mysql_protocol import connect_mysql_protocol


class MySQLConnector(DialectConnector):
    name = "MYSQL"

    def is_connection_error(self, error):
        from pipeline.container_recovery import is_recoverable_connection_error
        return is_recoverable_connection_error(error)

    def connection_closed(self, conn):
        return getattr(conn, "open", True) is False or getattr(conn, "open", True) == 0

    def restore_session_statements(self, schema, statements):
        # Persistent schema/data already exist. Replaying DDL or DML could
        # destroy the evidence or duplicate rows; only replay session settings.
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
        # User variables and transaction/global state are not reproducible by
        # blindly replaying their assignments after a lost connection.
        normalized = []
        for sql in restore:
            # Older generated rounds configured these session-capable buffers
            # globally. Restore only this allowlist on the replacement session.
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

    def text_comparator(self, conn, original_sql, mutated_sql, original, mutated):
        metadata = {}

        def output_collation(sql, result, column):
            if len(set(result.columns)) != len(result.columns):
                raise ValueError("Duplicate output labels prevent MySQL collation resolution")
            label = result.columns[column].replace('`', '``')
            query = (f"SELECT COLLATION(`valscope_text`.`{label}`) FROM "
                     f"({sql.rstrip('; ')}) AS `valscope_text` LIMIT 1")
            rows = self.execute(conn, query).rows
            if not rows or not rows[0][0]:
                raise ValueError("Cannot resolve MySQL output collation")
            return rows[0][0]

        def compare(column, left, right):
            if column not in metadata:
                collation = output_collation(original_sql, original, column)
                if collation != output_collation(mutated_sql, mutated, column):
                    raise ValueError("Original and mutated text collations differ")
                with self.query_cursor(conn) as cursor:
                    cursor.execute("SELECT CHARACTER_SET_NAME FROM information_schema.COLLATIONS "
                                   "WHERE COLLATION_NAME = %s", (collation,))
                    row = cursor.fetchone()
                if not row or not all(re.fullmatch(r"[A-Za-z0-9_]+", name)
                                      for name in (collation, row[0])):
                    raise ValueError("Invalid MySQL collation metadata")
                metadata[column] = collation, row[0]
            collation, charset = metadata[column]
            expression = f"CAST(%s AS CHAR CHARACTER SET {charset}) COLLATE {collation}"
            with self.query_cursor(conn) as cursor:
                cursor.execute(f"SELECT STRCMP({expression}, {expression})", (left, right))
                value = cursor.fetchone()[0]
            if value not in (-1, 0, 1):
                raise ValueError("MySQL did not return a text ordering")
            return int(value)

        return compare

    def connect_once(self, db_config, *, connect_database, autocommit, purpose):
        return connect_mysql_protocol(
            db_config,
            connect_database=connect_database,
            autocommit=autocommit,
            purpose=purpose,
            default_port=13306,
            default_user="root",
            default_password="123456",
        )
