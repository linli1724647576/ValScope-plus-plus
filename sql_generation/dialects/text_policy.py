"""Character-set policy derived from one database configuration."""

from __future__ import annotations

from dataclasses import dataclass
import re


_SQL_NAME = re.compile(r"^[A-Za-z0-9_]+$")
_MYSQL_0900_DIALECTS = {"MYSQL", "PERCONA"}
MYSQL_PROTOCOL_DIALECTS = {
    "MYSQL", "MARIADB", "TIDB", "OCEANBASE", "PERCONA", "POLARDB",
    "ALISQL", "VITESS",
}
_FIXED_CASE_SENSITIVE_DIALECTS = {"CRATEDB", "MONETDB", "VIRTUOSO"}


@dataclass(frozen=True)
class MySQLTextPolicy:
    charset: str
    collation: str | None
    configured: bool

    @property
    def table_options_sql(self) -> str:
        if not self.configured:
            return ""
        options = f"DEFAULT CHARACTER SET {self.charset}"
        if self.collation:
            options += f" COLLATE {self.collation}"
        return options

    @property
    def database_options_sql(self) -> str:
        if not self.configured:
            return ""
        options = f"CHARACTER SET {self.charset}"
        if self.collation:
            options += f" COLLATE {self.collation}"
        return options


@dataclass(frozen=True)
class PostgreSQLTextPolicy:
    encoding: str
    collation: str | None
    case_sensitive: bool
    configured: bool
    create_case_insensitive_collation: bool = False

    @property
    def collation_sql(self) -> str:
        if not self.collation:
            return ""
        escaped = self.collation.replace('"', '""')
        return f'COLLATE "{escaped}"'

    @property
    def setup_sql(self) -> str:
        if not self.create_case_insensitive_collation or not self.collation:
            return ""
        escaped = self.collation.replace('"', '""')
        return (
            f'CREATE COLLATION IF NOT EXISTS "{escaped}" '
            "(provider = icu, locale = 'und-u-ks-level2', "
            "deterministic = false);"
        )

def resolve_mysql_text_policy(
    db_config: dict | None,
    dialect_name: str | None = None,
) -> MySQLTextPolicy:
    """Resolve connection and DDL text settings from ``db_config``."""
    config = db_config or {}
    configured = any(
        key in config for key in ("charset", "case_sensitive", "collation")
    )
    charset = str(config.get("charset") or "utf8mb4")
    _validate_sql_name("charset", charset)

    collation_value = config.get("collation")
    collation = str(collation_value) if collation_value not in (None, "") else None
    if collation:
        _validate_sql_name("collation", collation)

    if "case_sensitive" in config and collation is None:
        case_sensitive = _parse_bool(config["case_sensitive"], "case_sensitive")
        if charset.lower() != "utf8mb4":
            raise ValueError(
                "db_config.collation is required when case_sensitive is set "
                f"for charset {charset!r}"
            )
        dialect = str(dialect_name or config.get("dialect") or "MYSQL").upper()
        if dialect in _MYSQL_0900_DIALECTS:
            collation = (
                "utf8mb4_0900_as_cs" if case_sensitive
                else "utf8mb4_0900_ai_ci"
            )
        else:
            collation = (
                "utf8mb4_bin" if case_sensitive
                else "utf8mb4_general_ci"
            )

    return MySQLTextPolicy(charset, collation, configured)


def resolve_postgresql_text_policy(
    db_config: dict | None,
) -> PostgreSQLTextPolicy:
    config = db_config or {}
    configured = _is_configured(config)
    encoding = normalize_utf8_charset(config.get("charset"), "POSTGRESQL")
    case_sensitive = parse_case_sensitive(config, default=True)
    explicit_collation = config.get("collation")
    if explicit_collation not in (None, ""):
        collation = str(explicit_collation)
        _validate_sql_name("collation", collation)
        create_collation = False
    elif not case_sensitive:
        collation = "valscope_extension_case_insensitive"
        create_collation = True
    else:
        collation = None
        create_collation = False
    return PostgreSQLTextPolicy(
        encoding,
        collation,
        case_sensitive,
        configured,
        create_collation,
    )


def parse_case_sensitive(db_config: dict | None, default: bool = True) -> bool:
    config = db_config or {}
    if "case_sensitive" not in config:
        return default
    return _parse_bool(config["case_sensitive"], "case_sensitive")


def normalize_utf8_charset(value, dialect_name: str) -> str:
    charset = str(value or "UTF8")
    if charset.lower().replace("-", "") not in {"utf8", "utf8mb4"}:
        raise ValueError(
            f"{dialect_name} supports only UTF-8 in db_config.charset, "
            f"got {charset!r}"
        )
    return "UTF8"


def validate_text_policy(dialect_name: str, db_config: dict | None) -> None:
    config = db_config or {}
    if not _is_configured(config):
        return
    dialect = str(dialect_name).upper()
    if dialect in MYSQL_PROTOCOL_DIALECTS:
        resolve_mysql_text_policy(config, dialect)
        return
    if dialect in {"POSTGRES", "POSTGRESQL"}:
        resolve_postgresql_text_policy(config)
        return
    if dialect in {"DUCKDB", "SQLITE", "SQLITE3"}:
        normalize_utf8_charset(config.get("charset"), dialect)
        parse_case_sensitive(config)
        if config.get("collation") not in (None, ""):
            raise ValueError(
                f"{dialect} derives collation from db_config.case_sensitive; "
                "remove db_config.collation"
            )
        return
    if dialect in _FIXED_CASE_SENSITIVE_DIALECTS:
        normalize_utf8_charset(config.get("charset"), dialect)
        if not parse_case_sensitive(config):
            raise ValueError(
                f"{dialect} has no portable connection-level "
                "case-insensitive collation; case_sensitive must be true"
            )
        if config.get("collation") not in (None, ""):
            raise ValueError(f"{dialect} does not support db_config.collation")


def _is_configured(config: dict) -> bool:
    return any(
        key in config for key in ("charset", "case_sensitive", "collation")
    )


def _parse_bool(value, key: str) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, int) and value in {0, 1}:
        return bool(value)
    normalized = str(value).strip().lower()
    if normalized in {"true", "yes", "on", "1"}:
        return True
    if normalized in {"false", "no", "off", "0"}:
        return False
    raise ValueError(f"db_config.{key} must be a boolean, got {value!r}")


def _validate_sql_name(key: str, value: str) -> None:
    if not _SQL_NAME.fullmatch(value):
        raise ValueError(
            f"db_config.{key} must contain only letters, digits, and underscores"
        )
