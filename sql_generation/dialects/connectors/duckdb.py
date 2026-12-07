"""Embedded DuckDB connector."""

import os
from contextlib import contextmanager

from .base import DialectConnector
from ..text_policy import parse_case_sensitive


class DuckDBConnector(DialectConnector):
    name = "DUCKDB"
    embedded = True
    database_extension = ".duckdb"

    @contextmanager
    def query_cursor(self, conn):
        # DuckDB.cursor() creates a separate session. Use the actual connection
        # so SET options and temporary objects survive across statements.
        yield conn

    def text_comparator(self, conn, original_sql, mutated_sql, original, mutated):
        statements = {}

        def expression(sql, result, column, parameter):
            # DuckDB identifiers are case insensitive, including quoted ones.
            labels = [label.lower() for label in result.columns]
            if len(set(labels)) != len(labels):
                raise ValueError("Duplicate output labels prevent DuckDB collation resolution")
            label = result.columns[column].replace('"', '""')
            source = self.prepare_statement(sql).rstrip('; \r\n')
            # LIMIT 0 retains the bound expression's collation but evaluates
            # no source rows. COALESCE transfers that collation to the supplied
            # non-NULL value, including column and explicit COLLATE policies.
            donor = f'(SELECT "{label}" FROM ({source}) AS valscope_text LIMIT 0)'
            return f'COALESCE(CAST(${parameter} AS VARCHAR), {donor})'

        def compare(column, left, right):
            if column not in statements:
                comparisons = []
                for sql, result in ((original_sql, original), (mutated_sql, mutated)):
                    lhs = expression(sql, result, column, 1)
                    rhs = expression(sql, result, column, 2)
                    comparisons.append(
                        f"CASE WHEN {lhs} < {rhs} THEN -1 WHEN {lhs} > {rhs} THEN 1 ELSE 0 END"
                    )
                statements[column] = "SELECT " + ", ".join(comparisons)
            with self.query_cursor(conn) as cursor:
                signs = cursor.execute(statements[column], [left, right]).fetchone()
            if not signs or any(type(sign) is not int or sign not in (-1, 0, 1) for sign in signs):
                raise ValueError("DuckDB did not return a text ordering")
            if signs[0] != signs[1]:
                raise ValueError("Original and mutated output collations give different text orderings")
            return signs[0]

        return compare

    def connect_once(self, db_config, *, connect_database, autocommit, purpose):
        import duckdb

        path = str(db_config.get("path") or db_config.get("database_path") or db_config.get("database") or ":memory:")
        if path != ":memory:" and not os.path.splitext(path)[1]:
            path += ".duckdb"
        conn = duckdb.connect(path)
        self.execute_setup(conn, "SET TimeZone='UTC'")
        if "case_sensitive" in db_config:
            collation = "binary" if parse_case_sensitive(db_config) else "nocase"
            self.execute_setup(conn, f"SET default_collation='{collation}'")
        if db_config.get("threads"):
            self.execute_setup(conn, f"SET threads={int(db_config['threads'])}")
        return conn
