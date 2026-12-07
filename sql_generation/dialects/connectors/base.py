"""Database connection component owned by a SQL dialect."""

from __future__ import annotations

import time
from collections.abc import Mapping
from contextlib import contextmanager
from pathlib import Path

from contracts.execution import QueryResult
from .scripts import is_query, split_script
from .session import RoundSession, SessionRecoveryError


class DialectConnector:
    """Uniform connection lifecycle used by pipeline stages."""

    name = "GENERIC"
    embedded = False
    database_extension = ""

    def __init__(self):
        self.dialect = None

    def connect(
        self,
        db_config: dict,
        *,
        connect_database: bool = True,
        autocommit: bool = False,
        purpose: str = "query",
    ):
        try:
            return self.connect_once(
                db_config,
                connect_database=connect_database,
                autocommit=autocommit,
                purpose=purpose,
            )
        except Exception as first_error:
            if self.embedded or not (
                db_config.get("container_name") or db_config.get("container")
            ):
                raise
            from pipeline.container_recovery import is_recoverable_connection_error

            # Authentication and other deterministic connection errors should
            # reach the caller immediately; only a dead/reset server session
            # justifies container recovery and a bounded reconnect loop.
            if not is_recoverable_connection_error(first_error):
                raise
            if db_config.get("container_recovery_enabled", True) is False:
                raise
            from pipeline.container_recovery import ensure_database_container

            ensure_database_container(db_config)
            deadline = time.monotonic() + float(db_config.get("container_ready_timeout", 30))
            retry_error = first_error
            while time.monotonic() < deadline:
                try:
                    return self.connect_once(
                        db_config,
                        connect_database=connect_database,
                        autocommit=autocommit,
                        purpose=purpose,
                    )
                except Exception as exc:
                    if not is_recoverable_connection_error(exc):
                        raise
                    retry_error = exc
                    time.sleep(0.5)
            raise retry_error from first_error

    def connect_once(self, db_config, *, connect_database, autocommit, purpose):
        raise NotImplementedError

    def is_connection_error(self, error):
        """Dialect-specific errors for which a round session may be restored."""
        return False

    def connection_closed(self, conn):
        return False

    def restore_session_statements(self, schema, statements):
        raise RuntimeError(f"{self.name} does not support restoring round sessions")

    def connection_diagnostics(self, db_config):
        """Bounded server/container evidence, when supported by this connector."""
        return {}

    def restore_round_connection(self, db_config, schema, statements):
        """Reconnect to existing data and verify SQL readiness after restoration."""
        restore = self.restore_session_statements(schema, statements)
        timeout = float(db_config.get("container_ready_timeout", 30)) if not self.embedded else 0
        deadline = time.monotonic() + timeout
        container_checked = False
        while True:
            conn = None
            try:
                # One bounded retry loop owns recovery; calling connect() here
                # would nest another Docker/retry deadline on every attempt.
                conn = self.connect_once(db_config, connect_database=True, autocommit=True, purpose="query")
                for statement in restore:
                    self.execute_setup(conn, statement)
                self.execute(conn, "SELECT 1")
                return conn, len(restore)
            except Exception as error:
                self.close_connection(conn)
                if not self.is_connection_error(error) or time.monotonic() >= deadline:
                    raise
                if (not container_checked and not self.embedded
                        and db_config.get("container_recovery_enabled", True)
                        and (db_config.get("container_name") or db_config.get("container"))):
                    from pipeline.container_recovery import ensure_database_container
                    remaining = max(0.1, deadline - time.monotonic())
                    recovery_config = dict(db_config, container_recovery_timeout=min(
                        float(db_config.get("container_recovery_timeout", 30)), remaining))
                    ensure_database_container(recovery_config)
                    container_checked = True
                time.sleep(0.5)

    @contextmanager
    def resume_round_session(self, db_config, schema_statements, statements):
        """Open a saved round without executing its schema/data scripts again."""
        if self.embedded:
            path = Path(db_config.get("path") or db_config.get("database_path") or db_config["database"])
            if not path.is_file():
                raise FileNotFoundError(f"Cannot resume missing round database: {path}")
        try:
            conn, _ = self.restore_round_connection(db_config, schema_statements, statements)
        except Exception as error:
            raise SessionRecoveryError(f"Cannot resume round session: {error}") from error
        session = RoundSession(self, db_config, conn, schema_statements)
        session.statements = list(statements)
        try:
            yield session
        finally:
            self.close_connection(session.connection)

    @staticmethod
    def close_connection(conn):
        if conn is not None:
            try:
                conn.close()
            except Exception:
                pass

    @contextmanager
    def open_round_session(self, db_config, schema_statements):
        schema = tuple(schema_statements)
        with self.open_round(db_config, schema) as original:
            session = RoundSession(self, db_config, original, schema)
            try:
                yield session
            finally:
                if session.connection is not original:
                    self.close_connection(session.connection)

    def prepare_statement(self, statement: str) -> str:
        """Return a statement in the form expected by this database driver."""
        return statement

    @contextmanager
    def query_cursor(self, conn):
        cursor = conn.cursor()
        try:
            yield cursor
        finally:
            cursor.close()

    def execute(self, conn, statement: str) -> QueryResult:
        """Execute once, consume all rows, and release the query cursor."""
        with self.query_cursor(conn) as cursor:
            cursor.execute(self.prepare_statement(statement))
            columns = tuple(str(item[0]) for item in cursor.description or ())
            rows = cursor.fetchall() if cursor.description else ()
            # Some connectors expose dictionary cursors even for queries.
            # Repeated column labels cannot be reconstructed losslessly.
            if rows and isinstance(rows[0], Mapping) and len(set(columns)) != len(columns):
                raise ValueError("Mapping cursor cannot preserve duplicate column labels")
            values = tuple(tuple(row[name] for name in columns) if isinstance(row, Mapping)
                           else tuple(row) for row in rows)
            return QueryResult(columns, values)

    def text_comparator(self, conn, original_sql, mutated_sql, original, mutated):
        """Create a pair-scoped text ordering provider for the comparator."""
        def compare(column, left, right):
            raise ValueError(f"{self.name} does not provide result text ordering")
        return compare

    def execute_setup(self, conn, statement: str) -> None:
        self.execute(conn, statement)

    def explain(self, conn, statement: str) -> QueryResult:
        """Capture a diagnostic plan without executing the query with ANALYZE."""
        return self.execute(conn, "EXPLAIN " + statement)

    def schema_columns(self, conn):
        """Read declared nullability, never infer constraints from row data.

        Keep catalog/schema qualifiers so duplicate table names cannot supply
        facts for another relation. Dialects without INFORMATION_SCHEMA can
        override this public metadata interface.
        """
        result = self.execute(conn, "SELECT table_catalog, table_schema, table_name, "
                              "column_name, is_nullable, data_type FROM information_schema.columns")
        return tuple({"table": tuple(str(p) for p in (catalog, schema, table) if p),
                      "column": str(column), "nonnull": str(nullable).upper() == "NO",
                      "data_type": str(data_type)}
                     for catalog, schema, table, column, nullable, data_type in result.rows)

    def split_script(self, sql: str, *, query_blocks=False):
        quotes = getattr(self.dialect.parser, "identifier_quotes", ('"', '`'))
        return split_script(sql, identifier_quotes=quotes, query_blocks=query_blocks)

    @staticmethod
    def is_query(statement):
        return is_query(statement)

    def round_config(self, db_config, round_dir):
        """Return an isolated round target without changing caller settings."""
        config = dict(db_config or {})
        config["database"] = Path(round_dir).name
        if self.embedded and not (config.get("path") or config.get("database_path")):
            config["path"] = str((Path(round_dir) / (config["database"] + self.database_extension)).resolve())
        return config

    @contextmanager
    def open_round(self, db_config, schema_statements):
        """Initialize schema once and yield the target connection.

        Server database-management statements run on a maintenance connection
        when the dialect requires reconnecting. Indexes are already included
        in schema.sql; callers must not execute indexes.sql again.
        """
        statements = tuple(schema_statements)
        if self.embedded:
            path = db_config.get("path") or db_config.get("database_path") or db_config.get("database")
            if path and str(path) != ":memory:":
                path = Path(path)
                if not path.suffix:
                    path = Path(str(path) + self.database_extension)
                if path.exists():
                    raise FileExistsError(f"Round database already exists: {path}")
        conn = None
        try:
            conn = self.connect(db_config, connect_database=False, autocommit=True)
            if self.dialect.requires_database_reconnect():
                for statement in statements:
                    if self.dialect.is_database_management_statement(statement):
                        self.execute_setup(conn, statement)
                conn.close()
                conn = None
                conn = self.connect(db_config, connect_database=True, autocommit=True)
                for statement in statements:
                    if not self.dialect.is_database_management_statement(statement):
                        self.execute_setup(conn, statement)
            else:
                for statement in statements:
                    self.execute_setup(conn, statement)
            yield conn
        finally:
            self.close_connection(conn)
