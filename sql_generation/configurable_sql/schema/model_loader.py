"""Schema/table/index generation driven by configurable grammar settings."""

import re
import random
from itertools import permutations
from typing import Any, Dict, List, Mapping, Optional

from data_structures.column import Column
from data_structures.table import Table


DEFAULT_SCHEMA: Dict[str, Any] = {
    "tables": [
        {
            "name": "t1",
            "row_count": 36,
            "primary_key": "c1",
            "columns": [
                {"name": "c1", "type": "INT", "category": "numeric", "nullable": False},
                {"name": "c2", "type": "VARCHAR(255)", "category": "string", "nullable": False},
                {"name": "c3", "type": "VARCHAR(255)", "category": "string", "nullable": True},
                {"name": "c4", "type": "INT", "category": "numeric", "nullable": True},
                {"name": "c5", "type": "DATE", "category": "datetime", "nullable": False},
                {"name": "c6", "type": "VARCHAR(10)", "category": "string", "nullable": False},
            ],
            "indexes": [
                {"columns": ["c6", "c4"]},
                {"columns": ["c5"]},
            ],
        },
        {
            "name": "t2",
            "row_count": 4,
            "primary_key": "c1",
            "columns": [
                {"name": "c1", "type": "INT", "category": "numeric", "nullable": False},
                {"name": "c2", "type": "INT", "category": "numeric", "nullable": False},
                {"name": "c3", "type": "DECIMAL(10,2)", "category": "numeric", "nullable": False},
                {"name": "c4", "type": "VARCHAR(50)", "category": "string", "nullable": False},
                {"name": "c5", "type": "DATE", "category": "datetime", "nullable": False},
                {"name": "c6", "type": "MEDIUMTEXT", "category": "string", "nullable": True},
                {"name": "c7", "type": "LONGTEXT", "category": "string", "nullable": True},
                {"name": "c8", "type": "MEDIUMBLOB", "category": "binary", "nullable": True},
                {"name": "c9", "type": "LONGBLOB", "category": "binary", "nullable": True},
                {"name": "c10", "type": "ENUM('value1','value2','value3')", "category": "string", "nullable": True},
                {"name": "c11", "type": "SET('a','b','c','d')", "category": "string", "nullable": True},
                {"name": "c12", "type": "BIT(8)", "category": "binary", "nullable": True},
                {"name": "c13", "type": "DATETIME", "category": "datetime", "nullable": True},
                {"name": "c14", "type": "FLOAT(8,2)", "category": "numeric", "nullable": True},
                {"name": "c15", "type": "DOUBLE(12,4)", "category": "numeric", "nullable": True},
                {"name": "c16", "type": "JSON", "category": "json", "nullable": True},
            ],
            "foreign_keys": [{"column": "c2", "ref_table": "t1", "ref_column": "c1"}],
            "indexes": [
                {"columns": ["c6"]},
                {"columns": ["c13", "c6"]},
                {"columns": ["c14"]},
            ],
        },
        {
            "name": "t3",
            "row_count": 0,
            "primary_key": "c1",
            "columns": [
                {"name": "c1", "type": "INT", "category": "numeric", "nullable": False},
                {"name": "c2", "type": "INT", "category": "numeric", "nullable": False},
                {"name": "c3", "type": "INT", "category": "numeric", "nullable": False},
                {"name": "c4", "type": "INT", "category": "numeric", "nullable": False},
                {"name": "c5", "type": "DATETIME", "category": "datetime", "nullable": True},
                {"name": "c6", "type": "TINYINT", "category": "numeric", "nullable": True},
                {"name": "c7", "type": "SMALLINT", "category": "numeric", "nullable": True},
                {"name": "c8", "type": "MEDIUMINT", "category": "numeric", "nullable": True},
                {"name": "c9", "type": "BIGINT", "category": "numeric", "nullable": True},
                {"name": "c10", "type": "LONGTEXT", "category": "string", "nullable": True},
                {"name": "c11", "type": "VARCHAR(255)", "category": "string", "nullable": True},
                {"name": "c12", "type": "TINYTEXT", "category": "string", "nullable": True},
                {"name": "c13", "type": "TINYBLOB", "category": "binary", "nullable": True},
                {"name": "c14", "type": "SET('x','y','z')", "category": "string", "nullable": True},
                {"name": "c15", "type": "TINYINT(1)", "category": "numeric", "nullable": True},
            ],
            "foreign_keys": [
                {"column": "c2", "ref_table": "t1", "ref_column": "c1"},
                {"column": "c3", "ref_table": "t2", "ref_column": "c1"},
            ],
            "indexes": [
                {"columns": ["c2"]},
                {"columns": ["c8"]},
                {"columns": ["c5"]},
            ],
        },
    ],
    "indexes": {
        "enabled": True,
        "primary_key_indexes": True,
    },
}


def _schema_spec(grammar_overrides: Optional[Mapping[str, Any]]) -> Dict[str, Any]:
    schema = dict(DEFAULT_SCHEMA)
    override = dict((grammar_overrides or {}).get("schema") or {})
    if "tables" in override:
        schema["tables"] = override["tables"]
    if "indexes" in override:
        merged_indexes = dict(schema.get("indexes") or {})
        merged_indexes.update(dict(override["indexes"] or {}))
        schema["indexes"] = merged_indexes
    return schema


def create_tables_from_schema_grammar(
    grammar_overrides: Optional[Mapping[str, Any]],
) -> List[Table]:
    """Build Table objects from the schema grammar section."""
    schema = _schema_spec(grammar_overrides)
    tables = []
    for table_spec in schema.get("tables") or []:
        table_name = str(table_spec["name"])
        columns = [
            Column(
                str(column_spec["name"]),
                str(column_spec["type"]),
                str(column_spec.get("category") or _infer_category(str(column_spec["type"]))),
                bool(column_spec.get("nullable", True)),
                table_name,
            )
            for column_spec in table_spec.get("columns") or []
        ]
        table = Table(
            name=table_name,
            columns=columns,
            primary_key=str(table_spec.get("primary_key") or ""),
            foreign_keys=list(table_spec.get("foreign_keys") or []),
        )
        if "row_count" not in table_spec:
            raise ValueError(
                f"schema.tables entry {table_name!r} must define row_count"
            )
        table.row_count = max(int(table_spec["row_count"]), 0)
        table.metadata = {}
        table.schema_indexes = list(table_spec.get("indexes") or [])
        tables.append(table)
    return tables


def allocate_schema_grammar_row_counts(
    tables: List[Table],
) -> Dict[str, int]:
    """Return per-table row counts defined directly on each table."""
    counts: Dict[str, int] = {}
    for table in tables:
        explicit = getattr(table, "row_count", None)
        if explicit is None:
            raise ValueError(f"table {table.name!r} must define row_count")
        counts[table.name] = max(int(explicit), 0)
    return counts


def generate_configurable_index_sqls(
    tables: List[Table],
    grammar_overrides: Optional[Mapping[str, Any]],
    dialect,
    *,
    rng=None,
) -> List[str]:
    """Generate CREATE INDEX statements from schema grammar settings."""
    schema = _schema_spec(grammar_overrides)
    index_config = schema.get("indexes") or {}
    if index_config.get("enabled", True) is False:
        return []

    index_sqls: List[str] = []
    rng = rng if rng is not None else random
    random_config = index_config.get("random") or {}
    for table in tables:
        table.indexes = []
        if table.primary_key and index_config.get("primary_key_indexes", True):
            _append_index(index_sqls, table, dialect, [table.primary_key], is_unique=True, suffix="pk")

        explicit_indexes = list(getattr(table, "schema_indexes", []) or [])
        if random_config.get("enabled", False):
            explicit_indexes += _random_table_indexes(table, random_config, explicit_indexes, rng)
        elif not explicit_indexes and index_config.get("auto_indexes", True):
            explicit_indexes = _default_table_indexes(table)

        for index_spec in explicit_indexes:
            columns = [str(column) for column in index_spec.get("columns", [])]
            if not columns:
                continue
            suffix = index_spec.get("name") or "_".join(columns)
            _append_index(
                index_sqls,
                table,
                dialect,
                columns,
                is_unique=bool(index_spec.get("unique", False)),
                suffix=str(suffix),
            )
    return index_sqls


def _index_range(config, key, default):
    value = config.get(key, default)
    low, high = (value, value) if type(value) is int else value
    if type(low) is not int or type(high) is not int or low < 0 or high < low:
        raise ValueError(f"schema.indexes.random.{key} must be a nonnegative integer or [min, max]")
    return low, high


def _random_table_indexes(table, config, explicit_indexes, rng):
    """Sample ordered column tuples without adding uniqueness constraints."""
    count_low, count_high = _index_range(config, "count", [1, 3])
    width_low, width_high = _index_range(config, "columns", [1, 3])
    if width_low < 1:
        raise ValueError("schema.indexes.random.columns must be at least 1")
    columns = [c.name for c in table.columns
               if c.name != table.primary_key and _is_indexable(c.data_type)
               and c.category in {"numeric", "string", "datetime", "boolean"}
               and not any(t in c.data_type.lower() for t in ("json", "geometry", "point"))]
    existing = {tuple(spec.get("columns", [])) for spec in explicit_indexes}
    pools = {width: [p for p in permutations(columns, width) if p not in existing]
             for width in range(width_low, min(width_high, len(columns)) + 1)}
    pools = {width: choices for width, choices in pools.items() if choices}
    indexes = []
    for _ in range(min(rng.randint(count_low, count_high), sum(map(len, pools.values())))):
        width = rng.choice(list(pools))
        choices = pools[width]
        selected = choices.pop(rng.randrange(len(choices)))
        indexes.append({"columns": list(selected)})
        if not choices:
            del pools[width]
    return indexes


def _append_index(
    index_sqls: List[str],
    table: Table,
    dialect,
    columns: List[str],
    *,
    is_unique: bool,
    suffix: str,
) -> None:
    valid_columns = [column for column in columns if table.has_column(column)]
    if not valid_columns:
        return
    index_name = f"idx_{table.name}_{suffix}"
    sql_columns = [_column_with_key_length(table, column) for column in valid_columns]
    index_sqls.append(
        dialect.get_create_index_sql(
            table_name=table.name,
            index_name=index_name,
            columns=sql_columns,
            is_unique=is_unique,
        )
    )
    table.add_index(index_name, valid_columns, is_primary=is_unique and valid_columns == [table.primary_key])


def _default_table_indexes(table: Table) -> List[Dict[str, Any]]:
    non_pk_columns = [column for column in table.columns if column.name != table.primary_key]
    indexable = [column for column in non_pk_columns if _is_indexable(column.data_type)]
    if not indexable:
        return []

    indexes: List[Dict[str, Any]] = [{"columns": [indexable[0].name]}]
    if len(indexable) >= 2:
        indexes.append({"columns": [indexable[0].name, indexable[1].name]})
    return indexes


def _column_with_key_length(table: Table, column_name: str) -> str:
    column = table.get_column(column_name)
    if column is None:
        return column_name
    data_type = column.data_type.lower()
    if _is_text_blob_type(data_type):
        return f"{column_name}(50)"
    varchar_length = _varchar_length(data_type)
    if varchar_length and varchar_length > 100:
        return f"{column_name}({min(63, varchar_length)})"
    return column_name


def _is_indexable(data_type: str) -> bool:
    lowered = data_type.lower()
    if "blob" in lowered:
        return False
    return True


def _is_text_blob_type(data_type: str) -> bool:
    lowered = data_type.lower()
    return "text" in lowered or "blob" in lowered


def _varchar_length(data_type: str) -> Optional[int]:
    match = re.search(r"varchar\((\d+)\)", data_type.lower())
    return int(match.group(1)) if match else None


def _infer_category(data_type: str) -> str:
    lowered = data_type.lower()
    if any(token in lowered for token in ["int", "decimal", "numeric", "float", "double", "real"]):
        return "numeric"
    if any(token in lowered for token in ["date", "time", "timestamp", "year"]):
        return "datetime"
    if "json" in lowered:
        return "json"
    if any(token in lowered for token in ["blob", "bit", "binary", "geometry", "point"]):
        return "binary"
    return "string"
