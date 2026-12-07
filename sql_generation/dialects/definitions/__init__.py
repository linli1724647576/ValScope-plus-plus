"""Concrete dialect definitions."""

from .mariadb import MariaDBDialect
from .monetdb import MonetDBDialect
from .mysql import MySQLDialect
from .oceanbase import OceanBaseDialect
from .percona import PerconaDialect
from .polardb import PolarDBDialect
from .postgresql import PostgreSQLDialect
from .tidb import TiDBDialect
from .duckdb import DuckDBDialect
from .sqlite import SQLiteDialect
from .alisql import AliSQLDialect
from .virtuoso import VirtuosoDialect
from .vitess import VitessDialect
from .cratedb import CrateDBDialect

__all__ = [
    "MariaDBDialect",
    "MonetDBDialect",
    "MySQLDialect",
    "OceanBaseDialect",
    "PerconaDialect",
    "PolarDBDialect",
    "PostgreSQLDialect",
    "TiDBDialect",
    "DuckDBDialect",
    "SQLiteDialect",
    "AliSQLDialect",
    "VirtuosoDialect",
    "VitessDialect",
    "CrateDBDialect",
]
