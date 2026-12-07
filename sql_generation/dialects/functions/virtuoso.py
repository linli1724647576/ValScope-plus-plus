"""Virtuoso SQL function mappings."""

from .base import DialectFunctionMapper, FunctionRule


def _args(renderer, node):
    return [renderer.render_node(child) for child in node.children]


def render_if(renderer, node):
    args = _args(renderer, node)
    return f"CASE WHEN {args[0]} THEN {args[1]} ELSE {args[2]} END"


def render_cast(renderer, node):
    args = _args(renderer, node)
    if not args:
        return "NULL"
    target = renderer._unquote_sql_value(args[1]).upper() if len(args) > 1 else "VARCHAR"
    target = {
        "SIGNED": "INTEGER", "UNSIGNED": "INTEGER", "CHAR": "VARCHAR",
        "TEXT": "LONG VARCHAR", "DATETIME": "DATETIME", "DOUBLE": "DOUBLE PRECISION",
    }.get(target, target)
    return f"CAST({args[0]} AS {target})"


def render_date(renderer, node):
    args = _args(renderer, node)
    return f"CAST({args[0]} AS DATE)" if args else "NULL"


def render_str_to_date(renderer, node):
    args = _args(renderer, node)
    if not args:
        return "NULL"
    # Virtuoso's native parser auto-detects the date layouts emitted by the
    # generator; it does not accept MySQL's separate format argument.
    return f"STRINGDATE({args[0]})"


def render_date_arithmetic(renderer, node):
    """Render MySQL date arithmetic through Virtuoso's DATEADD."""
    args = _args(renderer, node)
    if len(args) < 2:
        return "NULL"
    date_expr = args[0]
    if len(args) >= 3:
        unit = renderer._unquote_sql_value(args[1]).lower()
        value = args[2]
    else:
        unit = "day"
        value = args[1]
    if node.function.name.upper() in {"DATE_SUB", "SUBDATE"}:
        value = f"-({value})"
    return f"DATEADD('{unit}', {value}, {date_expr})"


def render_datediff(renderer, node):
    """MySQL DATEDIFF(end, start) expressed using Virtuoso's 3-arg form."""
    args = _args(renderer, node)
    if len(args) < 2:
        return "NULL"
    return f"DATEDIFF('day', {args[1]}, {args[0]})"


class VirtuosoFunctionMapper(DialectFunctionMapper):
    rules = {
        "IFNULL": FunctionRule("COALESCE"),
        "IF": FunctionRule(renderer=render_if),
        "CAST": FunctionRule(renderer=render_cast),
        "CONVERT": FunctionRule(renderer=render_cast),
        "DATE": FunctionRule(renderer=render_date),
        "STR_TO_DATE": FunctionRule(renderer=render_str_to_date),
        "CEIL": FunctionRule("CEILING"),
        "CEILING": FunctionRule("CEILING"),
        "POW": FunctionRule("POWER"),
        "SUBSTR": FunctionRule("SUBSTRING"),
        "STD": FunctionRule("STDDEV"),
        "STDDEV_SAMP": FunctionRule("STDDEV"),
        "VARIANCE": FunctionRule("VAR_SAMP"),
        "VAR_SAMP": FunctionRule("VAR_SAMP"),
        "LN": FunctionRule("LOG"),
        "DAY": FunctionRule("DAYOFMONTH"),
        "DATE_ADD": FunctionRule(renderer=render_date_arithmetic),
        "ADDDATE": FunctionRule(renderer=render_date_arithmetic),
        "DATE_SUB": FunctionRule(renderer=render_date_arithmetic),
        "SUBDATE": FunctionRule(renderer=render_date_arithmetic),
        "DATEDIFF": FunctionRule(renderer=render_datediff),
        "DATABASE": FunctionRule(supported=False),
        "SCHEMA": FunctionRule(supported=False),
        "VERSION": FunctionRule(supported=False),
        "CURRENT_CATALOG": FunctionRule(supported=False),
        "CURRENT_SCHEMA": FunctionRule(supported=False),
        "TIME": FunctionRule(supported=False),
        "DIV": FunctionRule(supported=False),
        "TIMEDIFF": FunctionRule(supported=False),
        "TIMESTAMPDIFF": FunctionRule(supported=False),
        "DATE_FORMAT": FunctionRule(supported=False),
        "REVERSE": FunctionRule(supported=False),
        "CONCAT_WS": FunctionRule(supported=False),
        "GROUP_CONCAT": FunctionRule(supported=False),
        "SUBSTRING_INDEX": FunctionRule(supported=False),
        "JSON_ARRAY": FunctionRule(supported=False),
        "JSON_OBJECT": FunctionRule(supported=False),
        "JSON_EXTRACT": FunctionRule(supported=False),
        "JSON_VALUE": FunctionRule(supported=False),
        "JSON_SET": FunctionRule(supported=False),
        "JSON_INSERT": FunctionRule(supported=False),
        "JSON_REPLACE": FunctionRule(supported=False),
        "JSON_REMOVE": FunctionRule(supported=False),
        "JSON_ARRAYAGG": FunctionRule(supported=False),
        "JSON_OBJECTAGG": FunctionRule(supported=False),
        "BIT_AND": FunctionRule(supported=False),
        "BIT_OR": FunctionRule(supported=False),
        "BIT_XOR": FunctionRule(supported=False),
        "SHA1": FunctionRule(supported=False),
        "SHA2": FunctionRule(supported=False),
        "REGEXP_INSTR": FunctionRule(supported=False),
        "REGEXP_SUBSTR": FunctionRule(supported=False),
        "ROW_NUMBER": FunctionRule(supported=False),
        "RANK": FunctionRule(supported=False),
        "DENSE_RANK": FunctionRule(supported=False),
        "NTILE": FunctionRule(supported=False),
        "CUME_DIST": FunctionRule(supported=False),
        "PERCENT_RANK": FunctionRule(supported=False),
        "LAG": FunctionRule(supported=False),
        "LEAD": FunctionRule(supported=False),
        "NTH_VALUE": FunctionRule(supported=False),
        "FIRST_VALUE": FunctionRule(supported=False),
        "LAST_VALUE": FunctionRule(supported=False),
    }
