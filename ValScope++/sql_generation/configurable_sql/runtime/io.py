"""File IO helpers for configurable SQL generation."""

import os

from data_structures.db_dialect import get_current_dialect


def save_sql_to_file(
    sql: str,
    output_dir: str = "generated_sql",
    file_type: str = "all",
    mode: str = "w",
    database_name: str = "test",
) -> str:
    """Save generated SQL to a schema/query file."""
    os.makedirs(output_dir, exist_ok=True)

    if file_type == "schema":
        filename = "schema.sql"
    elif file_type == "query":
        filename = "queries.sql"
    else:
        filename = "seedquery.sql"

    filepath = os.path.join(output_dir, filename)
    dialect = get_current_dialect()

    with open(filepath, mode, encoding="utf-8") as file_obj:
        if mode == "w":
            if file_type == "schema":
                drop_db_sql = dialect.get_drop_database_sql(database_name)
                create_db_sql = dialect.get_create_database_sql(database_name)
                file_obj.write(drop_db_sql)
                if drop_db_sql and not drop_db_sql.endswith("\n"):
                    file_obj.write("\n")
                file_obj.write(create_db_sql)
                if create_db_sql and not create_db_sql.endswith("\n"):
                    file_obj.write("\n")

            use_db_sql = dialect.get_use_database_sql(database_name)
            set_session_sql = dialect.get_session_settings_sql()
            if set_session_sql:
                file_obj.write(set_session_sql)
                if not set_session_sql.endswith("\n"):
                    file_obj.write("\n")
            if use_db_sql:
                file_obj.write(use_db_sql)
                if not use_db_sql.endswith("\n"):
                    file_obj.write("\n")
        file_obj.write(sql)

    return filepath
