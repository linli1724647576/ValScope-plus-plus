"""Independent OceanBase connector."""

from .base import DialectConnector
from .mysql_protocol import connect_mysql_protocol


class OceanBaseConnector(DialectConnector):
    name = "OCEANBASE"

    def connect_once(self, db_config, *, connect_database, autocommit, purpose):
        return connect_mysql_protocol(
            db_config,
            connect_database=connect_database,
            autocommit=autocommit,
            purpose=purpose,
            default_port=2881,
            default_user="root",
            default_password="",
        )
