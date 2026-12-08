"""MonetDB connector."""

from .base import DialectConnector


class MonetDBConnector(DialectConnector):
    name = "MONETDB"

    def connect_once(self, db_config, *, connect_database, autocommit, purpose):
        import pymonetdb

        conn = pymonetdb.connect(
            hostname=db_config.get("host", "127.0.0.1"),
            port=int(db_config.get("port", 50000)),
            username=db_config.get("user", "monetdb"),
            password=db_config.get("password") or "monetdb",
            database=db_config.get("monetdb_database") or db_config.get("database") or "monetdb",
            # MonetDB 11.55.7 can export a narrowed CTAS DECIMAL using the
            # source column's wider physical representation.  pymonetdb then
            # decodes the binary payload at the advertised, narrower width.
            binary=int(db_config.get("monetdb_binary") or 0),
        )
        conn.set_autocommit(autocommit)
        schema = str(db_config.get("schema") or "root").replace('"', '""')
        self.execute_setup(conn, f'SET SCHEMA "{schema}"')
        return conn
