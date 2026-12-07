"""Dialect-owned database connectors."""

from .base import DialectConnector
from .duckdb import DuckDBConnector
from .monetdb import MonetDBConnector
from .mysql import MySQLConnector
from .mariadb import MariaDBConnector
from .oceanbase import OceanBaseConnector
from .percona import PerconaConnector
from .polardb import PolarDBConnector
from .postgresql import PostgreSQLConnector
from .sqlite import SQLiteConnector
from .tidb import TiDBConnector
from .alisql import AliSQLConnector
from .virtuoso import VirtuosoConnector
from .vitess import VitessConnector
from .cratedb import CrateDBConnector

__all__ = [
    "DialectConnector", "DuckDBConnector", "MonetDBConnector",
    "MySQLConnector", "MariaDBConnector", "OceanBaseConnector",
    "PerconaConnector", "PolarDBConnector", "PostgreSQLConnector",
    "SQLiteConnector", "TiDBConnector", "AliSQLConnector", "VirtuosoConnector", "VitessConnector",
]
