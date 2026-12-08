"""AliSQL connector using the stateless MySQL wire-protocol helper."""

from .base import DialectConnector
from .mysql_protocol import connect_mysql_protocol


class AliSQLConnector(DialectConnector):
    name = "ALISQL"

    def connect_once(self, db_config, *, connect_database, autocommit, purpose):
        return connect_mysql_protocol(
            db_config,
            connect_database=connect_database,
            autocommit=autocommit,
            purpose=purpose,
            default_port=33306,
            default_user="root",
            default_password="123456",
        )
