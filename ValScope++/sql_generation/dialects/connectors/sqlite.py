"""Embedded SQLite connector."""

import os
import re
import sqlite3

from .base import DialectConnector
from ..text_policy import parse_case_sensitive


class SQLiteConnector(DialectConnector):
    name = "SQLITE"
    embedded = True
    database_extension = ".sqlite"

    def schema_columns(self, conn):
        columns = []
        for _, name, _ in self.execute(conn, "PRAGMA database_list").rows:
            quoted = '"' + str(name).replace('"', '""') + '"'
            tables = self.execute(conn, f"SELECT name FROM {quoted}.sqlite_master "
                                  "WHERE type IN ('table','view')").rows
            for (table,) in tables:
                literal = "'" + str(table).replace("'", "''") + "'"
                for row in self.execute(conn, f"PRAGMA {quoted}.table_xinfo({literal})").rows:
                    # SQLite ordinary PRIMARY KEY columns can contain NULL.
                    # Trust explicit/engine-reported NOT NULL, not the PK flag.
                    columns.append({"table": (str(name), str(table)), "column": str(row[1]),
                                    "nonnull": bool(row[3]), "data_type": str(row[2])})
        return tuple(columns)

    def connect_once(self, db_config, *, connect_database, autocommit, purpose):
        path = str(db_config.get("path") or db_config.get("database_path") or db_config.get("database") or ":memory:")
        if path != ":memory:" and not os.path.splitext(path)[1]:
            path += ".sqlite"
        conn = sqlite3.connect(
            path,
            timeout=float(db_config.get("timeout", 30)),
            isolation_level=None if autocommit else "",
        )
        conn.create_function(
            "regexp", 2,
            lambda pattern, value: 0 if value is None else int(re.search(str(pattern), str(value)) is not None),
        )
        if "charset" in db_config:
            self.execute_setup(conn, "PRAGMA encoding = 'UTF-8'")
        if "case_sensitive" in db_config:
            case_sensitive = parse_case_sensitive(db_config)
            self.execute_setup(
                conn,
                f"PRAGMA case_sensitive_like = {'ON' if case_sensitive else 'OFF'}",
            )
            if not case_sensitive:
                def compare_casefold(left, right):
                    folded_left = str(left).casefold()
                    folded_right = str(right).casefold()
                    return (folded_left > folded_right) - (folded_left < folded_right)

                # SQLite CTAS columns always use BINARY. Override both names
                # on this connection so source and materialized tables agree.
                conn.create_collation("BINARY", compare_casefold)
                conn.create_collation("NOCASE", compare_casefold)
        self.execute_setup(conn, "PRAGMA foreign_keys = ON")
        return conn
