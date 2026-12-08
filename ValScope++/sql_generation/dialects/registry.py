"""Dialect registry and current dialect state."""

from __future__ import annotations

from typing import Dict, Type

from .base import Dialect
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


_DIALECTS: Dict[str, Type[Dialect]] = {
    "MYSQL": MySQLDialect,
    "MARIADB": MariaDBDialect,
    "MONETDB": MonetDBDialect,
    "TIDB": TiDBDialect,
    "OCEANBASE": OceanBaseDialect,
    "PERCONA": PerconaDialect,
    "POLARDB": PolarDBDialect,
    "POSTGRESQL": PostgreSQLDialect,
    "POSTGRES": PostgreSQLDialect,
    "DUCKDB": DuckDBDialect,
    "SQLITE": SQLiteDialect,
    "SQLITE3": SQLiteDialect,
    "ALISQL": AliSQLDialect,
    "VIRTUOSO": VirtuosoDialect,
    "VIRTUSO": VirtuosoDialect,
    "VITESS": VitessDialect,
    "VITNESS": VitessDialect,
    "CRATEDB": CrateDBDialect,
    "CRATE": CrateDBDialect,
}

_current_dialect: Dialect | None = None


def get_dialect(dialect_name: str, db_config: dict | None = None) -> Dialect:
    normalized = dialect_name.upper()
    if normalized not in _DIALECTS:
        raise ValueError(f"Unsupported database dialect: {dialect_name}")
    return _DIALECTS[normalized]().configure(db_config)


def set_current_dialect(dialect_name: str, db_config: dict | None = None) -> None:
    global _current_dialect
    _current_dialect = get_dialect(dialect_name, db_config)


def get_current_dialect() -> Dialect:
    global _current_dialect
    if _current_dialect is None:
        set_current_dialect("MYSQL")
    return _current_dialect
