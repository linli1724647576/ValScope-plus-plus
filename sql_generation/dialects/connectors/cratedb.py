"""CrateDB PostgreSQL-wire connector."""

from .base import DialectConnector


class CrateDBConnector(DialectConnector):
    name = "CRATEDB"

    def connect_once(self, db_config, *, connect_database, autocommit, purpose):
        import psycopg2
        from psycopg2.extras import RealDictCursor

        conn = psycopg2.connect(
            host=db_config.get("host", "127.0.0.1"),
            port=int(db_config.get("port", 5432)),
            user=db_config.get("user", "crate"),
            password=db_config.get("password") or "",
            dbname=db_config.get("database", "doc"),
            connect_timeout=10,
            cursor_factory=RealDictCursor,
        )
        conn.autocommit = autocommit
        return conn
