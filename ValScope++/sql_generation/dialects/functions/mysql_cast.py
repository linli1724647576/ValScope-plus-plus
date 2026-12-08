"""Stateless CAST spelling helpers for MySQL-compatible SQL engines."""

def _normalize_cast_target(target):
    normalized = " ".join(str(target or "").upper().strip().split())
    base = normalized.split("(", 1)[0].strip()
    parameters = normalized[len(base):]

    if base == "NUMERIC":
        return f"DECIMAL{parameters}"
    if base in {"FLOAT", "DOUBLE", "DOUBLE PRECISION", "REAL"}:
        return f"DECIMAL{parameters}"
    if base in {"BOOLEAN", "BOOL"}:
        return "SIGNED"
    if base == "VARCHAR":
        return f"CHAR{parameters}"
    if base in {
        "STRING",
        "TEXT",
        "TINYTEXT",
        "MEDIUMTEXT",
        "LONGTEXT",
        "ENUM",
        "SET",
    }:
        return "CHAR"
    if base == "BIT" or base in {"BYTEA", "VARBINARY"}:
        return "BINARY"
    integer_base = base.removesuffix(" UNSIGNED").removesuffix(" SIGNED")
    if integer_base in {
        "TINYINT",
        "SMALLINT",
        "MEDIUMINT",
        "INT",
        "INTEGER",
        "BIGINT",
    }:
        return "UNSIGNED" if normalized.endswith(" UNSIGNED") else "SIGNED"
    if base in {
        "TIMESTAMP",
        "TIMESTAMP WITHOUT TIME ZONE",
        "TIMESTAMP WITH TIME ZONE",
    }:
        return "DATETIME"
    if base == "JSONB":
        return "JSON"
    return normalized


def render_cast(renderer, node):
    args = [renderer.render_node(child) for child in node.children]
    target = renderer._unquote_sql_value(args[1])
    return f"CAST({args[0]} AS {_normalize_cast_target(target)})"


