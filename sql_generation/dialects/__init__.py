"""Renderer/rewriter based SQL dialect system."""

from .base import Dialect
from .capabilities import DialectCapabilities
from .definitions import (
    MariaDBDialect,
    MonetDBDialect,
    MySQLDialect,
    OceanBaseDialect,
    PerconaDialect,
    PolarDBDialect,
    PostgreSQLDialect,
    TiDBDialect,
    DuckDBDialect,
    SQLiteDialect,
    AliSQLDialect,
    VirtuosoDialect,
    VitessDialect,
    CrateDBDialect,
)
from .registry import get_current_dialect, get_dialect, set_current_dialect

__all__ = [
    "Dialect",
    "DialectCapabilities",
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
    "get_current_dialect",
    "get_dialect",
    "set_current_dialect",
]
