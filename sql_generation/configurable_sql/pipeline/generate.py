"""End-to-end pipeline for grammar-based configurable SQL generation."""

from __future__ import annotations

import json
import os
import random
from datetime import datetime
from typing import Dict, Optional

from data_structures.db_dialect import get_current_dialect
from sql_generation.function_modeling import create_sample_functions

from ..generation.facade import generate_configurable_sql
from ..runtime.io import save_sql_to_file
from ..schema.ddl import generate_create_table_sql
from ..schema.dml import generate_insert_sql
from ..schema.model_loader import (
    allocate_schema_grammar_row_counts,
    create_tables_from_schema_grammar,
    generate_configurable_index_sqls,
)


def _load_configurable_grammar(path: str) -> Dict:
    abs_path = os.path.abspath(path)
    suffix = os.path.splitext(abs_path)[1].lower()
    with open(abs_path, "r", encoding="utf-8") as file_obj:
        if suffix in {".yaml", ".yml"}:
            try:
                import yaml
            except Exception as exc:
                raise RuntimeError("PyYAML is required to load YAML grammar files") from exc
            return yaml.safe_load(file_obj) or {}
        return json.load(file_obj)


def _table_insert_order(tables):
    table_by_name = {table.name: table for table in tables}
    visited = set()
    ordered = []

    def visit(table):
        if table.name in visited:
            return
        visited.add(table.name)
        for fk in table.foreign_keys:
            ref_table = table_by_name.get(fk["ref_table"])
            if ref_table:
                visit(ref_table)
        ordered.append(table)

    for table in tables:
        visit(table)
    return ordered


def _generate_primary_keys(tables, row_counts):
    primary_keys = {}
    for table in tables:
        count = row_counts.get(table.name, 0)
        primary_keys[table.name] = list(range(1, count + 1))
    return primary_keys


def _write_schema(tables, grammar_overrides, output_dir: str, database_name: str, *, index_sqls=None) -> str:
    create_sqls = [generate_create_table_sql(table) for table in tables]
    row_counts = allocate_schema_grammar_row_counts(tables)
    primary_keys = _generate_primary_keys(tables, row_counts)
    insert_sqls = [
        generate_insert_sql(
            table,
            num_rows=row_counts.get(table.name, 0),
            existing_primary_keys=primary_keys,
            primary_key_values=primary_keys[table.name],
        )
        for table in _table_insert_order(tables)
    ]
    if index_sqls is None:
        index_sqls = generate_configurable_index_sqls(
            tables, grammar_overrides, get_current_dialect())
    # Some dialects (e.g. CrateDB) intentionally suppress unsupported index
    # DDL by returning an empty string; do not send blank statements to the
    # database executor.
    schema_sql = "\n\n".join(s for s in (create_sqls + insert_sqls + index_sqls) if s.strip())
    return save_sql_to_file(
        schema_sql,
        output_dir=output_dir,
        file_type="schema",
        database_name=database_name,
    )


def _write_indexes_file(index_sqls, output_dir: str, database_name: str) -> None:
    if not index_sqls:
        return
    indexes_file_path = os.path.join(output_dir, "indexes.sql")
    dialect = get_current_dialect()
    with open(indexes_file_path, "a", encoding="utf-8") as file_obj:
        use_db_sql = dialect.get_use_database_sql(database_name)
        if use_db_sql:
            file_obj.write(use_db_sql)
            if not use_db_sql.endswith("\n"):
                file_obj.write("\n")
        file_obj.write("\n\n".join(index_sqls))


def Generate(
    subquery_depth: int = 3,
    num_queries: int = 15,
    query_type: str = "default",
    use_database_tables: bool = False,
    db_config: Optional[Dict] = None,
    output_dir: str = "generated_sql",
    database_name: Optional[str] = None,
    generator_mode: str = "configurable",
    grammar_path: Optional[str] = None,
):
    """Generate schema/data/query SQL files via the configurable grammar pipeline."""
    del subquery_depth

    seed = random.SystemRandom().randint(1, 2**31 - 1)
    random.seed(seed)
    query_seed_rng = random.Random(seed)

    resolved_db_config = db_config or {}
    get_current_dialect().configure(resolved_db_config)
    target_database = database_name or resolved_db_config.get("database") or "test"
    os.makedirs(output_dir, exist_ok=True)

    generator_mode = (generator_mode or "configurable").lower()
    if query_type == "configurable":
        generator_mode = "configurable"
    if generator_mode not in {"configurable", "grammar"}:
        raise ValueError(
            "Only grammar-based configurable SQL generation is supported; "
            f"got generator_mode={generator_mode!r}."
        )

    grammar_overrides = _load_configurable_grammar(
        grammar_path or "grammars/logic_pushdown.yaml"
    )

    if use_database_tables:
        if str(resolved_db_config.get("dialect", "")).upper() in {"DUCKDB", "SQLITE"}:
            required_keys = ["database", "dialect"]
        else:
            required_keys = ["host", "port", "database", "user", "password", "dialect"]
        missing_keys = [
            key for key in required_keys if resolved_db_config.get(key) in (None, "")
        ]
        if missing_keys:
            raise ValueError(
                "use_database_tables=True requires db_config keys: "
                f"{', '.join(required_keys)}; missing: {', '.join(missing_keys)}"
            )

        from database_metadata_fetcher import DatabaseMetadataFetcher

        fetcher = DatabaseMetadataFetcher(
            host=resolved_db_config.get("host", ""),
            port=resolved_db_config.get("port", 0),
            database=resolved_db_config["database"],
            user=resolved_db_config.get("user", ""),
            password=resolved_db_config.get("password", ""),
            dialect=resolved_db_config["dialect"],
        )
        if fetcher.connect():
            tables = fetcher.get_all_tables_info()
            fetcher.disconnect()
            print(f"Retrieved from database {len(tables)} table structures")
        else:
            print("Database connection failed; use grammar schema")
            tables = create_tables_from_schema_grammar(grammar_overrides)
    else:
        tables = create_tables_from_schema_grammar(grammar_overrides)

    functions = create_sample_functions()
    is_using_database_tables = use_database_tables and len(tables) > 0

    index_sqls = []
    if not is_using_database_tables:
        index_sqls = generate_configurable_index_sqls(
            tables, grammar_overrides, get_current_dialect())
        schema_filepath = _write_schema(
            tables,
            grammar_overrides,
            output_dir,
            target_database,
            index_sqls=index_sqls,
        )
        _write_indexes_file(index_sqls, output_dir, target_database)
    else:
        print("Use database table structure; skip schema and insert generation")
        schema_filepath = "[Working with database tables; no schema file generated]"

    query_filepath = save_sql_to_file(
        "",
        output_dir=output_dir,
        file_type="query",
        database_name=target_database,
    )
    error_log_path = os.path.join(output_dir, "query_generation_errors.log")
    with open(error_log_path, "w", encoding="utf-8") as error_log:
        error_log.write(
            "# SQL Query Generate Error Log - "
            f"{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n"
        )
        error_log.write(f"# Target number of queries: {num_queries}\n")
        error_log.write(f"# Seed: {seed}\n\n")

    batch_size = 1000
    total_success_generated = 0
    total_failed_generated = 0
    for batch_start in range(0, num_queries, batch_size):
        current_batch_size = min(batch_size, num_queries - batch_start)
        batch_queries = []
        success_count = 0
        fail_count = 0
        error_types = {}

        for offset in range(current_batch_size):
            error_type = "UnknownError"
            error_message = ""
            success = False
            for retry_count in range(10):
                try:
                    sql = generate_configurable_sql(
                        tables,
                        functions,
                        grammar_overrides=grammar_overrides,
                        seed=query_seed_rng.randint(1, 2**31 - 1),
                    )
                    batch_queries.append(sql)
                    success = True
                    success_count += 1
                    break
                except Exception as exc:
                    error_type = type(exc).__name__
                    error_message = str(exc)[:100]

            if not success:
                fail_count += 1
                error_types[error_type] = error_types.get(error_type, 0) + 1
                with open(error_log_path, "a", encoding="utf-8") as error_log:
                    error_log.write(f"[{batch_start + offset + 1}/{num_queries}] Build Failed:\n")
                    error_log.write(f"  Error Type: {error_type}\n")
                    error_log.write(f"  Error Message: {error_message}\n")
                    error_log.write("  Number of Retries: 10\n\n")

        save_sql_to_file(
            "\n\n".join(query.rstrip("; \n") + ";" for query in batch_queries) + "\n\n",
            output_dir=output_dir,
            file_type="query",
            mode="a",
            database_name=target_database,
        )
        total_success_generated += success_count
        total_failed_generated += fail_count

        batch_number = batch_start // batch_size + 1
        with open(error_log_path, "a", encoding="utf-8") as error_log:
            error_log.write(f"=== Batch {batch_number} Completed ===\n")
            error_log.write(f"Total Batch Queries: {current_batch_size}\n")
            error_log.write(f"Successfully Generated!: {success_count}\n")
            error_log.write(f"Build Failed: {fail_count}\n")
            error_log.write(f"Error Type Statistics: {error_types}\n\n")

        print(f"=== Batch {batch_number} Completed ===")
        print(f"Total Batch Queries: {current_batch_size}")
        print(f"Successfully Generated!: {success_count}")
        print(f"Build Failed: {fail_count}")
        print(f"Error Type Statistics: {error_types}")

    generation_rate = (
        (total_success_generated / num_queries) * 100 if num_queries else 0.0
    )
    with open(error_log_path, "a", encoding="utf-8") as error_log:
        error_log.write("=== Final stats ===\n")
        error_log.write(f"Target number of queries: {num_queries}\n")
        error_log.write(f"Successfully Generated!: {total_success_generated}\n")
        error_log.write(f"Build Failed: {total_failed_generated}\n")
        error_log.write(f"Generation rate: {generation_rate:.2f}%\n")
        error_log.write(
            f"\nGenerate Log Created Time: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n"
        )

    if not is_using_database_tables:
        print(f"Schema SQLSaved to: {schema_filepath}")
    else:
        print("Use database table structure; no schema file generated")
    print(f"Query SQLSaved to: {query_filepath}")
    print(f"Error log saved to: {error_log_path}")
    print(f"Target number of queries: {num_queries}")
    print(f"Actual Generated Quantity: {total_success_generated}")
    print(f"Generation rate: {generation_rate:.2f}%")
