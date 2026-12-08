"""MariaDB function definitions."""

from .base import DialectFunctionMapper, FunctionRule


def render_cast(renderer, node):
    args = [renderer.render_node(child) for child in node.children]
    target = renderer._unquote_sql_value(args[1]).upper()
    base, separator, parameters = target.partition("(")
    if base.strip() == "NUMERIC":
        # NUMERIC is a column-type synonym, but MariaDB CAST requires DECIMAL.
        # Keep explicit precision/scale and the server defaults when omitted.
        target = "DECIMAL" + separator + parameters
    target = {
        "BIGINT": "SIGNED",
        "INTEGER": "SIGNED",
        "INT": "SIGNED",
        "SMALLINT": "SIGNED",
        "TINYINT": "SIGNED",
        "DOUBLE": "DECIMAL",
        "DOUBLE PRECISION": "DECIMAL",
        "REAL": "DECIMAL",
        "TIMESTAMP": "DATETIME",
        "TIMESTAMP WITHOUT TIME ZONE": "DATETIME",
        "TIMESTAMP WITH TIME ZONE": "DATETIME",
        "TEXT": "CHAR",
        "VARCHAR": "CHAR",
        "BOOLEAN": "UNSIGNED",
        "BOOL": "UNSIGNED",
    }.get(target, target)
    return f"CAST({args[0]} AS {target})"


class MariaDBFunctionMapper(DialectFunctionMapper):
    rules = {
        "CAST": FunctionRule(renderer=render_cast),
        "SCHEMA": FunctionRule("DATABASE"),
        "DATABASE": FunctionRule("DATABASE"),
    }
