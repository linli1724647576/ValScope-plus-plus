"""PostgreSQL connector."""

from .base import DialectConnector
from ..text_policy import resolve_postgresql_text_policy


class PostgreSQLConnector(DialectConnector):
    name = "POSTGRESQL"

    def text_comparator(self, conn, original_sql, mutated_sql, original, mutated):
        from psycopg2 import sql

        statements = {}

        def output_ordering(statement, result, column):
            # Positional aliases also work for duplicate/quoted output labels.
            aliases = ", ".join(f'"v{i}"' for i in range(len(result.columns)))
            source = self.prepare_statement(statement).rstrip('; \r\n')
            donor = (f'(SELECT "v{column}" FROM ({source}) AS valscope_text '
                     f'({aliases}) LIMIT 0)')
            # pg_collation_for/pg_typeof inspect the bound expression. LIMIT 0
            # avoids evaluating source rows, even for empty or NULL outputs.
            probe = (
                'SELECT c.oid, n.nspname, c.collname, '
                f'pg_catalog.pg_typeof({donor})::oid '
                'FROM pg_catalog.pg_collation c '
                'JOIN pg_catalog.pg_namespace n ON n.oid = c.collnamespace '
                f'WHERE c.oid = pg_catalog.pg_collation_for({donor})::pg_catalog.regcollation::oid'
            )
            with self.query_cursor(conn) as cursor:
                cursor.execute(probe)
                row = cursor.fetchone()
            if not row:
                raise ValueError("Cannot resolve PostgreSQL output collation")
            # char(n) ignores trailing spaces; text/varchar do not. Unknown
            # collatable extension/domain types need their own operator proof.
            types = {25: 'text', 1043: 'text', 1042: 'bpchar'}
            if row[3] not in types:
                raise ValueError(f"Unsupported PostgreSQL text output type OID: {row[3]}")
            return row[:3], types[row[3]]

        def compare(column, left, right):
            if column not in statements:
                old_collation, old_type = output_ordering(original_sql, original, column)
                new_collation, new_type = output_ordering(mutated_sql, mutated, column)
                if old_collation[0] != new_collation[0]:
                    raise ValueError("Original and mutated text collations differ")
                collation = sql.Identifier(old_collation[1], old_collation[2])
                comparisons = []
                for type_name in (old_type, new_type):
                    value = sql.SQL('CAST(%s AS pg_catalog.{}) COLLATE {}').format(
                        sql.Identifier(type_name), collation)
                    comparisons.append(sql.SQL(
                        'CASE WHEN {0} < {0} THEN -1 WHEN {0} > {0} THEN 1 ELSE 0 END'
                    ).format(value))
                statements[column] = sql.SQL('SELECT ') + sql.SQL(', ').join(comparisons)
            with self.query_cursor(conn) as cursor:
                cursor.execute(statements[column], (left, right, left, right) * 2)
                signs = cursor.fetchone()
            if not signs or len(signs) != 2 or any(type(sign) is not int or sign not in (-1, 0, 1)
                                                  for sign in signs):
                raise ValueError("PostgreSQL did not return a text ordering")
            if signs[0] != signs[1]:
                raise ValueError("Original and mutated output types give different text orderings")
            return signs[0]

        return compare

    def connect_once(self, db_config, *, connect_database, autocommit, purpose):
        import psycopg2

        target = db_config["database"]
        maintenance = self.dialect.get_maintenance_database_name(target)
        conn = psycopg2.connect(
            host=db_config.get("host", "127.0.0.1"),
            port=int(db_config.get("port", 5432)),
            user=db_config.get("user", "postgres"),
            password=db_config.get("password") or "",
            dbname=target if connect_database else maintenance,
            connect_timeout=10,
        )
        policy = resolve_postgresql_text_policy(db_config)
        if policy.configured:
            conn.set_client_encoding(policy.encoding)
        conn.autocommit = autocommit
        if connect_database and policy.setup_sql:
            self.execute_setup(conn, policy.setup_sql)
        return conn
