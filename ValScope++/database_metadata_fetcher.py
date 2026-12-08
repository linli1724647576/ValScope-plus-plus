"""Fetch table/column/index metadata and map it into internal Table objects."""

from __future__ import annotations

from typing import Dict, List, Optional

from data_structures.column import Column
from data_structures.table import Table


class DatabaseMetadataFetcher:
    """Load schema metadata from INFORMATION_SCHEMA for supported MySQL-like DBs."""

    def __init__(
        self,
        host: str,
        port: int,
        database: str,
        user: str,
        password: str,
        dialect: str = "MYSQL",
    ) -> None:
        self.host = host
        self.port = port
        self.database = database
        self.user = user
        self.password = password
        self.dialect = (dialect or "MYSQL").upper()
        self._conn = None

    def connect(self) -> bool:
        """Open a metadata connection. Returns True on success."""
        if self._conn is not None:
            return True
        from sql_generation.dialects import get_dialect

        try:
            dialect = get_dialect(self.dialect)
            self._conn = dialect.connect(
                {
                    "host": self.host,
                    "port": self.port,
                    "database": self.database,
                    "user": self.user,
                    "password": self.password,
                    "dialect": self.dialect,
                },
                connect_database=True,
                autocommit=True,
                purpose="metadata",
            )
            return True
        except Exception as exc:
            print(f"Failed to connect to {self.dialect}: {exc}")
            self._conn = None
            return False

    def disconnect(self) -> None:
        """Close the current metadata connection if open."""
        if self._conn is not None:
            try:
                self._conn.close()
            finally:
                self._conn = None

    def get_all_tables_info(self) -> List[Table]:
        """Build `Table` models with columns, PK/FK relations, and index info."""
        if self._conn is None:
            if not self.connect():
                return []

        if self.dialect == "DUCKDB":
            return self._get_duckdb_tables_info()
        if self.dialect == "SQLITE":
            return self._get_sqlite_tables_info()
        if self.dialect in {"VIRTUOSO", "VIRTUSO"}:
            return self._get_virtuoso_tables_info()
        if self.dialect in {"CRATEDB", "CRATE"}:
            return self._get_cratedb_tables_info()

        table_names = self._fetch_table_names()
        columns_by_table = self._fetch_columns()
        primary_keys = self._fetch_primary_keys()
        foreign_keys = self._fetch_foreign_keys()
        indexes = self._fetch_indexes()
        unique_constraints = self._fetch_unique_constraints()
        row_counts = self._fetch_table_row_counts(table_names)

        tables: List[Table] = []
        for table_name in table_names:
            columns = columns_by_table.get(table_name, [])
            primary_key_cols = primary_keys.get(table_name, [])
            primary_key = primary_key_cols[0] if primary_key_cols else ""
            table = Table(
                name=table_name,
                columns=columns,
                primary_key=primary_key,
                foreign_keys=foreign_keys.get(table_name, []),
                indexes=[],
                unique_constraints=unique_constraints.get(table_name, []),
                row_count=row_counts.get(table_name),
            )
            for index in indexes.get(table_name, []):
                table.add_index(
                    index_name=index["name"],
                    columns=index["columns"],
                    is_primary=index.get("is_primary", False),
                )
            tables.append(table)
        return tables

    def _get_cratedb_tables_info(self) -> List[Table]:
        """Load the portable table/column subset exposed by CrateDB."""
        table_rows = self._fetchall(
            """
            SELECT table_name
            FROM information_schema.tables
            WHERE table_schema = %s AND table_type = 'BASE TABLE'
            ORDER BY table_name
            """,
            (self.database,),
        )
        column_rows = self._fetchall(
            """
            SELECT table_name, column_name, data_type, is_nullable
            FROM information_schema.columns
            WHERE table_schema = %s
            ORDER BY table_name, ordinal_position
            """,
            (self.database,),
        )
        columns_by_table: Dict[str, List[Column]] = {}
        for row in column_rows:
            data_type = str(row.get("DATA_TYPE") or "")
            table_name = row["TABLE_NAME"]
            columns_by_table.setdefault(table_name, []).append(
                Column(
                    name=row["COLUMN_NAME"],
                    data_type=data_type,
                    category=self._infer_category(data_type, data_type),
                    is_nullable=str(row.get("IS_NULLABLE", "")).upper() == "YES",
                    table_name=table_name,
                )
            )
        table_names = [row["TABLE_NAME"] for row in table_rows]
        row_counts = self._fetch_table_row_counts(table_names)
        return [
            Table(
                name=table_name,
                columns=columns_by_table.get(table_name, []),
                primary_key="",
                foreign_keys=[],
                indexes=[],
                unique_constraints=[],
                row_count=row_counts.get(table_name),
            )
            for table_name in table_names
        ]

    def _get_virtuoso_tables_info(self) -> List[Table]:
        """Load Virtuoso metadata through portable ODBC catalog functions."""
        cursor = self._conn.cursor()
        try:
            table_names = sorted({
                row.table_name
                for row in cursor.tables(
                    catalog=self.database or "DB", schema="DBA", tableType="TABLE"
                ).fetchall()
                if not str(row.table_name).startswith("SYS_")
            })
            tables: List[Table] = []
            for table_name in table_names:
                columns = []
                for row in cursor.columns(
                    table=table_name, catalog=self.database or "DB", schema="DBA"
                ).fetchall():
                    data_type = str(row.type_name or "VARCHAR")
                    columns.append(Column(
                        name=row.column_name,
                        data_type=data_type,
                        category=self._infer_category(data_type, data_type),
                        is_nullable=bool(row.nullable),
                        table_name=table_name,
                    ))

                primary_rows = cursor.primaryKeys(
                    table=table_name, catalog=self.database or "DB", schema="DBA"
                ).fetchall()
                primary_columns = [
                    row.column_name for row in sorted(primary_rows, key=lambda row: row.key_seq)
                ]
                foreign_keys = [
                    {
                        "column": row.fkcolumn_name,
                        "ref_table": row.pktable_name,
                        "ref_column": row.pkcolumn_name,
                    }
                    for row in cursor.foreignKeys(
                        foreignTable=table_name,
                        foreignCatalog=self.database or "DB",
                        foreignSchema="DBA",
                    ).fetchall()
                ]
                index_entries = {}
                for row in cursor.statistics(
                    table=table_name, catalog=self.database or "DB", schema="DBA", unique=False
                ).fetchall():
                    if not row.index_name or not row.column_name:
                        continue
                    entry = index_entries.setdefault(
                        row.index_name,
                        {"columns": [], "unique": not bool(row.non_unique)},
                    )
                    entry["columns"].append((int(row.ordinal_position or 0), row.column_name))

                qualified = f'"DB"."DBA"."{str(table_name).replace(chr(34), chr(34) * 2)}"'
                cursor.execute(f"SELECT COUNT(*) FROM {qualified}")
                row_count = int(cursor.fetchone()[0])
                unique_constraints = [primary_columns] if primary_columns else []
                table = Table(
                    name=table_name,
                    columns=columns,
                    primary_key=primary_columns[0] if primary_columns else "",
                    foreign_keys=foreign_keys,
                    indexes=[],
                    unique_constraints=unique_constraints,
                    row_count=row_count,
                )
                for index_name, entry in index_entries.items():
                    index_columns = [name for _, name in sorted(entry["columns"])]
                    table.add_index(index_name, index_columns, is_primary=index_columns == primary_columns)
                    if entry["unique"] and index_columns not in table.unique_constraints:
                        table.unique_constraints.append(index_columns)
                tables.append(table)
            return tables
        finally:
            cursor.close()

    def _get_duckdb_tables_info(self) -> List[Table]:
        """Load DuckDB metadata without using MySQL INFORMATION_SCHEMA shapes."""
        cursor = self._conn.cursor()
        try:
            table_rows = cursor.execute(
                "SELECT schema_name, table_name FROM duckdb_tables() "
                "WHERE internal = false ORDER BY schema_name, table_name"
            ).fetchall()
            tables: List[Table] = []
            for schema_name, table_name in table_rows:
                escaped = str(table_name).replace("'", "''")
                column_rows = cursor.execute(f"PRAGMA table_info('{escaped}')").fetchall()
                columns: List[Column] = []
                primary_columns: List[str] = []
                for row in column_rows:
                    _, column_name, data_type, not_null, _, primary_key = row[:6]
                    columns.append(Column(
                        name=column_name,
                        data_type=data_type,
                        category=self._infer_category(data_type, data_type),
                        is_nullable=not bool(not_null),
                        table_name=table_name,
                    ))
                    if primary_key:
                        primary_columns.append(column_name)
                qualified = (
                    f'"{str(schema_name).replace(chr(34), chr(34) * 2)}".'
                    f'"{str(table_name).replace(chr(34), chr(34) * 2)}"'
                )
                row_count = int(cursor.execute(f"SELECT COUNT(*) FROM {qualified}").fetchone()[0])
                tables.append(Table(
                    name=table_name,
                    columns=columns,
                    primary_key=primary_columns[0] if primary_columns else "",
                    foreign_keys=[],
                    indexes=[],
                    unique_constraints=[primary_columns] if primary_columns else [],
                    row_count=row_count,
                ))
            return tables
        finally:
            cursor.close()

    def _get_sqlite_tables_info(self) -> List[Table]:
        """Load SQLite schema metadata through sqlite_master and PRAGMA."""
        cursor = self._conn.cursor()
        try:
            table_names = [
                row[0]
                for row in cursor.execute(
                    "SELECT name FROM sqlite_master "
                    "WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name"
                ).fetchall()
            ]
            tables: List[Table] = []
            for table_name in table_names:
                escaped = str(table_name).replace('"', '""')
                columns: List[Column] = []
                primary_columns: List[str] = []
                for _, column_name, data_type, not_null, _, primary_position in cursor.execute(
                    f'PRAGMA table_info("{escaped}")'
                ).fetchall():
                    columns.append(Column(
                        name=column_name,
                        data_type=data_type or "TEXT",
                        category=self._infer_category(data_type or "TEXT", data_type or "TEXT"),
                        is_nullable=not bool(not_null),
                        table_name=table_name,
                    ))
                    if primary_position:
                        primary_columns.append((int(primary_position), column_name))
                primary_columns = [name for _, name in sorted(primary_columns)]

                foreign_keys = []
                for fk in cursor.execute(f'PRAGMA foreign_key_list("{escaped}")').fetchall():
                    foreign_keys.append({
                        "column": fk[3],
                        "ref_table": fk[2],
                        "ref_column": fk[4],
                    })

                indexes = []
                unique_constraints = [primary_columns] if primary_columns else []
                for index_row in cursor.execute(f'PRAGMA index_list("{escaped}")').fetchall():
                    index_name = index_row[1]
                    is_unique = bool(index_row[2])
                    quoted_index = str(index_name).replace('"', '""')
                    index_columns = [
                        row[2] for row in cursor.execute(f'PRAGMA index_info("{quoted_index}")').fetchall()
                    ]
                    indexes.append({"name": index_name, "columns": index_columns, "is_unique": is_unique})
                    if is_unique and index_columns not in unique_constraints:
                        unique_constraints.append(index_columns)

                row_count = int(cursor.execute(f'SELECT COUNT(*) FROM "{escaped}"').fetchone()[0])
                table = Table(
                    name=table_name,
                    columns=columns,
                    primary_key=primary_columns[0] if primary_columns else "",
                    foreign_keys=foreign_keys,
                    indexes=[],
                    unique_constraints=unique_constraints,
                    row_count=row_count,
                )
                for index in indexes:
                    table.add_index(index["name"], index["columns"], is_primary=False)
                tables.append(table)
            return tables
        finally:
            cursor.close()

    def _fetch_table_row_counts(self, table_names: List[str]) -> Dict[str, int]:
        """Fetch exact row counts for generated schemas."""
        row_counts: Dict[str, int] = {}
        if self._conn is None:
            return row_counts
        for table_name in table_names:
            quoted_database = self._quote_identifier(self.database)
            quoted_table = self._quote_identifier(table_name)
            sql = f"SELECT COUNT(*) AS row_count FROM {quoted_database}.{quoted_table}"
            try:
                rows = self._fetchall(sql, ())
            except Exception:
                continue
            if rows:
                row_counts[table_name] = int(rows[0].get("ROW_COUNT", 0) or 0)
        return row_counts

    def _quote_identifier(self, value: str) -> str:
        return f"`{str(value).replace('`', '``')}`"

    def _fetchall(self, sql: str, params: tuple) -> List[Dict]:
        """Execute a metadata query and return rows as dicts."""
        if self._conn is None:
            return []
        with self._conn.cursor() as cursor:
            cursor.execute(sql, params)
            rows = list(cursor.fetchall())
            # PostgreSQL-wire drivers may preserve CrateDB's lower-case
            # information_schema labels, while other drivers return the
            # labels as written. Normalize mapping keys for callers.
            return [
                {str(key).upper(): value for key, value in row.items()}
                if hasattr(row, "items") else row
                for row in rows
            ]

    def _fetch_table_names(self) -> List[str]:
        """List all base table names in the current database."""
        sql = """
            SELECT TABLE_NAME
            FROM INFORMATION_SCHEMA.TABLES
            WHERE TABLE_SCHEMA = %s AND TABLE_TYPE = 'BASE TABLE'
            ORDER BY TABLE_NAME
        """
        rows = self._fetchall(sql, (self.database,))
        return [row["TABLE_NAME"] for row in rows]

    def _fetch_columns(self) -> Dict[str, List[Column]]:
        """Load columns and infer each column category used by SQL generation."""
        sql = """
            SELECT TABLE_NAME, COLUMN_NAME, DATA_TYPE, COLUMN_TYPE, IS_NULLABLE
            FROM INFORMATION_SCHEMA.COLUMNS
            WHERE TABLE_SCHEMA = %s
            ORDER BY TABLE_NAME, ORDINAL_POSITION
        """
        rows = self._fetchall(sql, (self.database,))
        columns_by_table: Dict[str, List[Column]] = {}
        for row in rows:
            table_name = row["TABLE_NAME"]
            data_type = row.get("DATA_TYPE") or ""
            column_type = row.get("COLUMN_TYPE") or data_type
            category = self._infer_category(data_type, column_type)
            is_nullable = str(row.get("IS_NULLABLE", "")).upper() == "YES"
            column = Column(
                name=row["COLUMN_NAME"],
                data_type=column_type,
                category=category,
                is_nullable=is_nullable,
                table_name=table_name,
            )
            columns_by_table.setdefault(table_name, []).append(column)
        return columns_by_table

    def _fetch_primary_keys(self) -> Dict[str, List[str]]:
        """Load primary key columns per table (ordered for composite PKs)."""
        sql = """
            SELECT TABLE_NAME, COLUMN_NAME, ORDINAL_POSITION
            FROM INFORMATION_SCHEMA.KEY_COLUMN_USAGE
            WHERE TABLE_SCHEMA = %s AND CONSTRAINT_NAME = 'PRIMARY'
            ORDER BY TABLE_NAME, ORDINAL_POSITION
        """
        rows = self._fetchall(sql, (self.database,))
        primary_keys: Dict[str, List[str]] = {}
        for row in rows:
            primary_keys.setdefault(row["TABLE_NAME"], []).append(row["COLUMN_NAME"])
        return primary_keys

    def _fetch_foreign_keys(self) -> Dict[str, List[Dict[str, str]]]:
        """Load foreign key relationships keyed by source table name."""
        sql = """
            SELECT TABLE_NAME, COLUMN_NAME, REFERENCED_TABLE_NAME, REFERENCED_COLUMN_NAME
            FROM INFORMATION_SCHEMA.KEY_COLUMN_USAGE
            WHERE TABLE_SCHEMA = %s AND REFERENCED_TABLE_NAME IS NOT NULL
            ORDER BY TABLE_NAME, ORDINAL_POSITION
        """
        rows = self._fetchall(sql, (self.database,))
        foreign_keys: Dict[str, List[Dict[str, str]]] = {}
        for row in rows:
            foreign_keys.setdefault(row["TABLE_NAME"], []).append(
                {
                    "column": row["COLUMN_NAME"],
                    "ref_table": row["REFERENCED_TABLE_NAME"],
                    "ref_column": row["REFERENCED_COLUMN_NAME"],
                }
            )
        return foreign_keys

    def _fetch_indexes(self) -> Dict[str, List[Dict[str, object]]]:
        """Load index definitions and merge multi-column index entries."""
        sql = """
            SELECT TABLE_NAME, INDEX_NAME, COLUMN_NAME, SEQ_IN_INDEX, NON_UNIQUE
            FROM INFORMATION_SCHEMA.STATISTICS
            WHERE TABLE_SCHEMA = %s
            ORDER BY TABLE_NAME, INDEX_NAME, SEQ_IN_INDEX
        """
        rows = self._fetchall(sql, (self.database,))
        indexes_by_table: Dict[str, Dict[str, Dict[str, object]]] = {}
        for row in rows:
            table_name = row["TABLE_NAME"]
            index_name = row["INDEX_NAME"]
            entry = indexes_by_table.setdefault(table_name, {}).setdefault(
                index_name,
                {
                    "name": index_name,
                    "columns": [],
                    "is_primary": str(index_name).upper() == "PRIMARY",
                    "is_unique": int(row.get("NON_UNIQUE", 1)) == 0,
                },
            )
            entry["columns"].append(row["COLUMN_NAME"])
        return {
            table_name: list(indexes.values())
            for table_name, indexes in indexes_by_table.items()
        }

    def _fetch_unique_constraints(self) -> Dict[str, List[List[str]]]:
        """Load UNIQUE constraint column sets per table."""
        sql = """
            SELECT tc.TABLE_NAME, kcu.COLUMN_NAME, kcu.ORDINAL_POSITION, tc.CONSTRAINT_NAME
            FROM INFORMATION_SCHEMA.TABLE_CONSTRAINTS tc
            JOIN INFORMATION_SCHEMA.KEY_COLUMN_USAGE kcu
              ON tc.CONSTRAINT_SCHEMA = kcu.CONSTRAINT_SCHEMA
             AND tc.TABLE_NAME = kcu.TABLE_NAME
             AND tc.CONSTRAINT_NAME = kcu.CONSTRAINT_NAME
            WHERE tc.TABLE_SCHEMA = %s
              AND tc.CONSTRAINT_TYPE = 'UNIQUE'
            ORDER BY tc.TABLE_NAME, tc.CONSTRAINT_NAME, kcu.ORDINAL_POSITION
        """
        rows = self._fetchall(sql, (self.database,))
        by_table: Dict[str, Dict[str, List[str]]] = {}
        for row in rows:
            table_entry = by_table.setdefault(row["TABLE_NAME"], {})
            table_entry.setdefault(row["CONSTRAINT_NAME"], []).append(row["COLUMN_NAME"])
        return {
            table_name: list(constraints.values())
            for table_name, constraints in by_table.items()
        }

    def _infer_category(self, data_type: str, column_type: str) -> str:
        """Map SQL data types to project categories used by expression builders."""
        base = str(data_type or "").strip().lower()
        column_type_lower = str(column_type or "").strip().lower()

        numeric_types = {
            "int",
            "integer",
            "bigint",
            "smallint",
            "tinyint",
            "mediumint",
            "float",
            "double",
            "decimal",
            "numeric",
            "real",
            "year",
        }
        datetime_types = {"date", "datetime", "timestamp", "time"}
        json_types = {"json"}
        binary_types = {
            "binary",
            "varbinary",
            "blob",
            "longblob",
            "mediumblob",
            "tinyblob",
            "geometry",
            "point",
            "linestring",
            "polygon",
            "multipoint",
            "multilinestring",
            "multipolygon",
            "geometrycollection",
            "bit",
        }
        boolean_types = {"boolean", "bool"}

        if base in numeric_types:
            if base == "tinyint" and column_type_lower.startswith("tinyint(1"):
                return "boolean"
            return "numeric"
        if base in datetime_types:
            return "datetime"
        if base in json_types:
            return "json"
        if base in binary_types:
            return "binary"
        if base in boolean_types:
            return "boolean"
        return "string"
