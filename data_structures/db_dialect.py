"""Compatibility facade for the renderer/rewriter dialect system."""

from sql_generation.dialects import Dialect, get_current_dialect as _get_current_dialect
from sql_generation.dialects import get_dialect as _get_dialect
from sql_generation.dialects import set_current_dialect as _set_current_dialect

DBDialect = Dialect


class DBDialectFactory:
    """Backward-compatible access to registered SQL dialects."""

    @classmethod
    def get_dialect(cls, dialect_name: str, db_config: dict | None = None) -> Dialect:
        return _get_dialect(dialect_name, db_config)

    @classmethod
    def set_current_dialect(cls, dialect_name: str, db_config: dict | None = None) -> None:
        _set_current_dialect(dialect_name, db_config)

    @classmethod
    def get_current_dialect(cls) -> Dialect:
        return _get_current_dialect()


def get_current_dialect() -> Dialect:
    return DBDialectFactory.get_current_dialect()


def set_current_dialect(dialect_name: str, db_config: dict | None = None) -> None:
    DBDialectFactory.set_current_dialect(dialect_name, db_config)


def set_dialect(dialect_name: str, db_config: dict | None = None) -> None:
    DBDialectFactory.set_current_dialect(dialect_name, db_config)


def get_dialect_config() -> Dialect:
    return DBDialectFactory.get_current_dialect()
