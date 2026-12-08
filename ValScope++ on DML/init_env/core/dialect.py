from contextlib import contextmanager
from contextvars import ContextVar
import os


class DialectConfig:
    def __init__(
        self,
        name: str,
        host: str = "",
        port: int | None = None,
        user: str = "",
        password: str = "",
        database: str = "",
        options: dict | None = None,
    ) -> None:
        self.name = name
        self.host = host
        self.port = port
        self.user = user
        self.password = password
        self.database = database
        self.options = options or {}


_DEFAULT_OPTIONS = {
    "driver": "mysql",
    "sqlglot_dialect": "mysql",
    "uses_database_statements": True,
    "fixed_database": False,
    "supports_geometry": True,
    "supports_json": True,
    "supports_enum_type": True,
    "supports_set_type": True,
    "supports_year_type": True,
    "supports_regexp": True,
    "supports_adddate": True,
    "supports_subdate": True,
    "supports_select_distinct": True,
    "supports_select_having": True,
    "supports_having_select_alias_reference": False,
    "supports_insert_ignore": True,
    "supports_insert_by_name": False,
    "supports_dml_returning": False,
    "insert_select_with_style": "before_select",
    "supports_update_low_priority": True,
    "supports_update_ignore": True,
    "supports_update_order_by_limit": True,
    "supports_update_join": True,
    "supports_update_from": False,
    "supports_delete_low_priority": True,
    "supports_delete_quick": True,
    "supports_delete_ignore": True,
    "supports_delete_order_by_limit": True,
    "supports_delete_multi_table": True,
    "supports_replace_low_priority": True,
    "supports_replace_delayed": True,
    "supports_replace_statement": True,
    "supports_replace_with": False,
    "supports_limit_offset": True,
    "supports_straight_join": True,
    "supports_right_join": True,
    "supports_intersect": True,
    "supports_except": True,
    "supports_dml_with": True,
    "supports_window_functions": False,
    "supports_foreign_keys": True,
    "supports_table_partitioning": False,
    "supports_dml_partition_clause": False,
    "supports_on_duplicate_key_update": True,
    "supports_subquery_in_join_on": True,
    "database_mode_auto": False,
    "database_default_single_on": False,
}


DIALECTS = {
    "mysql": DialectConfig(
        "mysql",
        host="127.0.0.1",
        port=13306,
        user="root",
        password="123456",
        database="",
        options={
            "supports_replace_delayed": False,
            "supports_having_select_alias_reference": True,
            "supports_window_functions": True,
            "supports_table_partitioning": True,
            "supports_dml_partition_clause": True,
        },
    ),
    "mariadb": DialectConfig(
        "mariadb",
        host="127.0.0.1",
        port=9901,
        user="root",
        password="123456",
        database="",
        options={
            "sqlglot_dialect": "mysql",
            "supports_dml_with": False,
            "supports_having_select_alias_reference": True,
            "supports_replace_delayed": False,
            "supports_window_functions": True,
            "supports_table_partitioning": True,
            "supports_dml_partition_clause": True,
        },
    ),
    "oceanbase": DialectConfig(
        "oceanbase",
        host=os.getenv("VALSCOPE_DML_OCEANBASE_HOST", "127.0.0.1"),
        port=int(os.getenv("VALSCOPE_DML_OCEANBASE_PORT", "2881")),
        user=os.getenv("VALSCOPE_DML_OCEANBASE_USER", "root"),
        password=os.getenv("VALSCOPE_DML_OCEANBASE_PASSWORD", ""),
        database=os.getenv("VALSCOPE_DML_OCEANBASE_DATABASE", ""),
        options={
            "sqlglot_dialect": "mysql",
            "supports_having_select_alias_reference": True,
            "supports_update_low_priority": False,
            "supports_update_order_by_limit": False,
            "supports_delete_low_priority": False,
            "supports_delete_quick": False,
            "supports_delete_ignore": False,
            "supports_delete_order_by_limit": False,
            "supports_replace_low_priority": False,
            "supports_replace_delayed": False,
            "supports_limit_offset": False,
        },
    ),
    "duckdb": DialectConfig(
        "duckdb",
        host="",
        port=None,
        user="",
        password="",
        database="",
        options={
            "driver": "duckdb",
            "sqlglot_dialect": "duckdb",
            "uses_database_statements": False,
            "supports_geometry": False,
            "supports_enum_type": False,
            "supports_set_type": False,
            "supports_year_type": False,
            "supports_regexp": False,
            "supports_adddate": False,
            "supports_subdate": False,
            "supports_insert_ignore": True,
            "supports_insert_by_name": True,
            "supports_dml_returning": True,
            "supports_update_low_priority": False,
            "supports_update_ignore": False,
            "supports_update_order_by_limit": False,
            "supports_update_join": False,
            "supports_update_from": True,
            "supports_delete_low_priority": False,
            "supports_delete_quick": False,
            "supports_delete_ignore": False,
            "supports_delete_order_by_limit": False,
            "supports_delete_multi_table": False,
            "supports_replace_low_priority": False,
            "supports_replace_delayed": False,
            "supports_replace_statement": False,
            "supports_straight_join": False,
            "supports_window_functions": True,
            "supports_foreign_keys": False,
            "supports_dml_partition_clause": False,
            "supports_on_duplicate_key_update": False,
        },
    ),
    "monetdb": DialectConfig(
        "monetdb",
        host="127.0.0.1",
        port=50000,
        user="monetdb",
        password="monetdb",
        database="mtdb",
        options={
            "driver": "monetdb",
            "sqlglot_dialect": "postgres",
            "uses_database_statements": False,
            "fixed_database": False,
            "supports_geometry": False,
            "supports_json": False,
            "supports_enum_type": False,
            "supports_set_type": False,
            "supports_year_type": False,
            "supports_regexp": False,
            "supports_adddate": False,
            "supports_subdate": False,
            "supports_insert_ignore": False,
            "supports_update_low_priority": False,
            "supports_update_ignore": False,
            "supports_update_order_by_limit": False,
            "supports_update_join": False,
            "supports_update_from": True,
            "supports_delete_low_priority": False,
            "supports_delete_quick": False,
            "supports_delete_ignore": False,
            "supports_delete_order_by_limit": False,
            "supports_delete_multi_table": False,
            "supports_replace_low_priority": False,
            "supports_replace_delayed": False,
            "supports_replace_statement": False,
            "supports_limit_offset": True,
            "supports_straight_join": False,
            "supports_window_functions": True,
            "supports_on_duplicate_key_update": False,
            "supports_foreign_keys": False,
            "supports_table_partitioning": False,
            "supports_dml_partition_clause": False,
        },
    ),
    "postgres": DialectConfig(
        "postgres",
        host=os.getenv("VALSCOPE_DML_POSTGRES_HOST", "127.0.0.1"),
        port=int(os.getenv("VALSCOPE_DML_POSTGRES_PORT", "5432")),
        user=os.getenv("VALSCOPE_DML_POSTGRES_USER", "postgres"),
        password=os.getenv("VALSCOPE_DML_POSTGRES_PASSWORD", "123456"),
        database=os.getenv("VALSCOPE_DML_POSTGRES_DATABASE", "test"),
        options={
            "driver": "postgres",
            "sqlglot_dialect": "postgres",
            "uses_database_statements": False,
            "fixed_database": True,
            "supports_geometry": False,
            "supports_json": True,
            "supports_enum_type": False,
            "supports_set_type": False,
            "supports_year_type": False,
            "supports_regexp": True,
            "supports_adddate": False,
            "supports_subdate": False,
            "supports_insert_ignore": False,
            "supports_insert_by_name": False,
            "supports_dml_returning": True,
            "supports_update_low_priority": False,
            "supports_update_ignore": False,
            "supports_update_order_by_limit": False,
            "supports_update_join": False,
            "supports_update_from": True,
            "supports_delete_low_priority": False,
            "supports_delete_quick": False,
            "supports_delete_ignore": False,
            "supports_delete_order_by_limit": False,
            "supports_delete_multi_table": False,
            "supports_replace_low_priority": False,
            "supports_replace_delayed": False,
            "supports_replace_statement": False,
            "supports_replace_with": False,
            "supports_straight_join": False,
            "supports_right_join": True,
            "supports_intersect": True,
            "supports_except": True,
            "supports_dml_with": True,
            "supports_window_functions": True,
            "supports_on_duplicate_key_update": False,
            "supports_foreign_keys": True,
            "supports_table_partitioning": False,
            "supports_dml_partition_clause": False,
        },
    ),
    "oracle": DialectConfig(
        "oracle",
        host=os.getenv("VALSCOPE_DML_ORACLE_HOST", "127.0.0.1"),
        port=int(os.getenv("VALSCOPE_DML_ORACLE_PORT", "1521")),
        user=os.getenv("VALSCOPE_DML_ORACLE_USER", "valscope_dml"),
        password=os.getenv("VALSCOPE_DML_ORACLE_PASSWORD", ""),
        database=os.getenv("VALSCOPE_DML_ORACLE_SERVICE", "VALSCOPE_DML"),
        options={
            "driver": "oracledb",
            "sqlglot_dialect": "oracle",
            "uses_database_statements": False,
            "fixed_database": True,
            "supports_geometry": False,
            "supports_json": False,
            "supports_enum_type": False,
            "supports_set_type": False,
            "supports_year_type": False,
            "supports_regexp": False,
            "supports_adddate": False,
            "supports_subdate": False,
            "supports_insert_ignore": False,
            "supports_insert_by_name": False,
            "supports_dml_returning": False,
            "supports_update_low_priority": False,
            "supports_update_ignore": False,
            "supports_update_order_by_limit": False,
            "supports_update_join": False,
            "supports_update_from": False,
            "supports_delete_low_priority": False,
            "supports_delete_quick": False,
            "supports_delete_ignore": False,
            "supports_delete_order_by_limit": False,
            "supports_delete_multi_table": False,
            "supports_replace_low_priority": False,
            "supports_replace_delayed": False,
            "supports_replace_statement": False,
            "supports_replace_with": False,
            "supports_limit_offset": True,
            "supports_straight_join": False,
            "supports_right_join": True,
            "supports_intersect": False,
            "supports_except": False,
            "supports_dml_with": False,
            "supports_window_functions": True,
            "supports_foreign_keys": True,
            "supports_table_partitioning": False,
            "supports_dml_partition_clause": False,
            "supports_on_duplicate_key_update": False,
            "supports_subquery_in_join_on": True,
        },
    ),
    "tidb": DialectConfig(
        "tidb",
        host="127.0.0.1",
        port=4000,
        user="root",
        password="123456",
        database="",
        options={
            "sqlglot_dialect": "mysql",
            "supports_geometry": False,
            "supports_having_select_alias_reference": True,
            "supports_update_low_priority": False,
            "supports_update_order_by_limit": False,
            "supports_delete_low_priority": False,
            "supports_delete_quick": False,
            "supports_delete_order_by_limit": False,
            "supports_limit_offset": False,
            "supports_straight_join": False,
            "supports_window_functions": True,
            "supports_subquery_in_join_on": False,
        },
    ),
    "polardb": DialectConfig(
        "polardb",
        host="127.0.0.1",
        port=8527,
        user="polardbx_root",
        password="123456",
        database="",
        options={
            "sqlglot_dialect": "polardbmysql",
            "supports_having_select_alias_reference": True,
            # PolarDB-X 5.4.21 accepts SELECT CTEs, but not WITH UPDATE/DELETE.
            "supports_update_with": False,
            "supports_delete_with": False,
            "supports_subquery_in_join_on": False,
            "supports_straight_join": False,
            "supports_cast_double": False,
            "supports_json_value": False,
            "supports_update_ignore": False,
            "supports_update_order_by_limit": False,
            "supports_delete_order_by_limit": False,
            "supports_limit_offset": False,
            "supports_foreign_keys": False,
            "database_mode_auto": True,
            "database_default_single_on": True,
        },
    ),
    "percona": DialectConfig(
        "percona",
        host="127.0.0.1",
        port=23306,
        user="root",
        password="123456",
        database="",
        options={
            "sqlglot_dialect": "mysql",
            "supports_having_select_alias_reference": True,
            "supports_window_functions": True,
            "supports_table_partitioning": True,
            "supports_dml_partition_clause": True,
        },
    ),
}

ALLOWED_DIALECTS = set(DIALECTS.keys())


def normalize_dialect(dialect: str) -> str:
    d = dialect.strip().lower()
    if d == "postgresql":
        d = "postgres"
    if d not in ALLOWED_DIALECTS:
        raise ValueError(f"Unsupported dialect: {dialect}")
    return d


_RUN_DB_CONFIG = ContextVar("valscope_dml_db_config", default=None)


@contextmanager
def db_config_scope(dialect: str, db_config: dict | None = None):
    """Apply settings for one run and restore the caller's settings on exit."""
    selected = normalize_dialect(dialect)
    settings = dict(db_config or {})
    if settings.get("port") is not None:
        settings["port"] = int(settings["port"])
    token = _RUN_DB_CONFIG.set((selected, settings))
    try:
        yield
    finally:
        _RUN_DB_CONFIG.reset(token)


def get_shared_db_config(dialect: str | None = None) -> dict:
    """Return a snapshot of the current run's explicit database settings."""
    active = _RUN_DB_CONFIG.get()
    if active is None:
        return {}
    selected, settings = active
    if dialect is not None and normalize_dialect(dialect) != selected:
        return {}
    return dict(settings)


def get_dialect_config(dialect: str) -> DialectConfig:
    d = normalize_dialect(dialect)
    base = DIALECTS[d]
    overrides = get_shared_db_config(d)
    if not overrides:
        return base
    fields = {key: overrides.get(key, getattr(base, key))
              for key in ("host", "port", "user", "password", "database")}
    if fields["port"] is not None:
        fields["port"] = int(fields["port"])
    return DialectConfig(base.name, **fields, options=dict(base.options))


def dialect_option(dialect: str, name: str, default=None):
    d = normalize_dialect(dialect)
    if name in DIALECTS[d].options:
        return DIALECTS[d].options[name]
    return _DEFAULT_OPTIONS.get(name, default)


def get_sqlglot_dialect(dialect: str) -> str:
    name = str(dialect_option(dialect, "sqlglot_dialect", "mysql"))
    if name == "polardbmysql":
        # Register lazily so reading connection config does not require SQLGlot.
        from init_env.utils.polardb_sqlglot import PolarDBMySQL  # noqa: F401
    return name


def get_supported_join_types(dialect: str) -> list[str]:
    types = ["JOIN", "INNER JOIN", "LEFT JOIN", "CROSS JOIN"]
    if dialect_option(dialect, "supports_right_join", True):
        types.append("RIGHT JOIN")
    if dialect_option(dialect, "supports_straight_join", True):
        types.append("STRAIGHT_JOIN")
    return types


def get_supported_set_ops(dialect: str) -> list[str]:
    ops = ["UNION", "UNION ALL"]
    if dialect_option(dialect, "supports_intersect", True):
        ops.append("INTERSECT")
    if dialect_option(dialect, "supports_except", True):
        ops.append("EXCEPT")
    return ops



def supports_update_tail(dialect: str) -> bool:
    return bool(dialect_option(dialect, "supports_update_order_by_limit", True))


def supports_delete_tail(dialect: str) -> bool:
    return bool(dialect_option(dialect, "supports_delete_order_by_limit", True))


def supports_limit_offset(dialect: str) -> bool:
    return bool(dialect_option(dialect, "supports_limit_offset", True))

def get_database_name(round_num: int) -> str:
    return f"databse{round_num}"
