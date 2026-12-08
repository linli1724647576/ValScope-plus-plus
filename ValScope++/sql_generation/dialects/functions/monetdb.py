"""MonetDB target-function definitions and render rules."""

from .base import DialectFunctionMapper, FunctionRule


def _args(renderer, node):
    return [renderer.render_node(child) for child in node.children]


def render_extract(part):
    def render(renderer, node):
        args = _args(renderer, node)
        return f"EXTRACT({part} FROM {args[0]})"

    return render


def render_extract_dynamic(renderer, node):
    args = _args(renderer, node)
    if len(args) < 2:
        return args[0] if args else "NULL"
    part = renderer._unquote_sql_value(args[0]).upper()
    return f"EXTRACT({part} FROM {args[1]})"


def render_datediff(renderer, node):
    args = _args(renderer, node)
    return f"CAST(({args[0]} - {args[1]}) AS INTEGER)"


def render_timestampdiff(renderer, node):
    args = _args(renderer, node)
    unit = renderer._unquote_sql_value(args[0]).upper()
    factor = {
        "SECOND": 1,
        "MINUTE": 60,
        "HOUR": 3600,
        "DAY": 86400,
        "WEEK": 604800,
    }.get(unit, 1)
    return f"CAST(EXTRACT(EPOCH FROM ({args[2]} - {args[1]})) / {factor} AS BIGINT)"


def render_div(renderer, node):
    args = _args(renderer, node)
    return f"CAST(({args[0]}) / NULLIF(({args[1]}), 0) AS BIGINT)"


def render_cast_to(target_type):
    def render(renderer, node):
        args = _args(renderer, node)
        return f"CAST({args[0]} AS {target_type})"

    return render


def render_round(renderer, node):
    args = _args(renderer, node)
    if len(args) == 1:
        return f"ROUND(CAST({args[0]} AS DECIMAL(18,4)), 0)"
    return f"ROUND(CAST({args[0]} AS DECIMAL(18,4)), {args[1]})"


def render_convert(renderer, node):
    args = _args(renderer, node)
    target = renderer._unquote_sql_value(args[1]).upper()
    target = {
        "SIGNED": "BIGINT",
        "UNSIGNED": "BIGINT",
        "CHAR": "TEXT",
        "DATETIME": "TIMESTAMP",
        "DOUBLE": "DOUBLE",
    }.get(target, target)
    return f"CAST({args[0]} AS {target})"


def render_cast(renderer, node):
    args = _args(renderer, node)
    if len(args) < 2:
        return f"CAST({args[0]} AS TEXT)" if args else "NULL"
    target = renderer._unquote_sql_value(args[1]).upper()
    target = {
        "SIGNED": "BIGINT",
        "UNSIGNED": "BIGINT",
        "CHAR": "TEXT",
        "DATETIME": "TIMESTAMP",
        "INTEGER": "INTEGER",
        "DOUBLE": "DOUBLE",
    }.get(target, target)
    return f"CAST({args[0]} AS {target})"


def render_if(renderer, node):
    args = _args(renderer, node)
    return f"CASE WHEN {args[0]} THEN {args[1]} ELSE {args[2]} END"


def render_unsupported_json(renderer, node):
    if node.children:
        return renderer.render_node(node.children[0])
    return "NULL"


def render_keyword(keyword):
    def render(renderer, node):
        return keyword

    return render


class MonetDBFunctionMapper(DialectFunctionMapper):
    rules = {
        "STD": FunctionRule("STDDEV_SAMP"),
        "STDDEV": FunctionRule("STDDEV_SAMP"),
        "VARIANCE": FunctionRule("VAR_SAMP"),
        "IFNULL": FunctionRule("COALESCE"),
        "IF": FunctionRule(renderer=render_if),
        "CONVERT": FunctionRule(renderer=render_convert),
        "CAST": FunctionRule(renderer=render_cast),
        "DIV": FunctionRule(renderer=render_div),
        "ROUND": FunctionRule(renderer=render_round),
        "DATE": FunctionRule(renderer=render_cast_to("DATE")),
        "TIME": FunctionRule(renderer=render_cast_to("TIME")),
        "DAY": FunctionRule(renderer=render_extract("DAY")),
        "YEAR": FunctionRule(renderer=render_extract("YEAR")),
        "MONTH": FunctionRule(renderer=render_extract("MONTH")),
        "HOUR": FunctionRule(renderer=render_extract("HOUR")),
        "MINUTE": FunctionRule(renderer=render_extract("MINUTE")),
        "SECOND": FunctionRule(renderer=render_extract("SECOND")),
        "DAYOFYEAR": FunctionRule(renderer=render_extract("DOY")),
        "EXTRACT": FunctionRule(renderer=render_extract_dynamic),
        "DAYNAME": FunctionRule(supported=False),
        "DATEDIFF": FunctionRule(renderer=render_datediff),
        "TIMESTAMPDIFF": FunctionRule(renderer=render_timestampdiff),
        "SCHEMA": FunctionRule(renderer=render_keyword("CURRENT_SCHEMA")),
        "DATABASE": FunctionRule(renderer=render_keyword("'monetdb'")),
        "VERSION": FunctionRule(renderer=render_keyword("(SELECT value FROM sys.env() WHERE name = 'monet_version')")),
        "REVERSE": FunctionRule(supported=False),
        "DATE_FORMAT": FunctionRule(supported=False),
        "STR_TO_DATE": FunctionRule(supported=False),
        "TIMEDIFF": FunctionRule(supported=False),
        "DATE_ADD": FunctionRule(supported=False),
        "DATE_SUB": FunctionRule(supported=False),
        "ADDDATE": FunctionRule(supported=False),
        "SUBDATE": FunctionRule(supported=False),
        "BIT_AND": FunctionRule(supported=False),
        "BIT_OR": FunctionRule(supported=False),
        "BIT_XOR": FunctionRule(supported=False),
        "JSON_ARRAYAGG": FunctionRule(supported=False),
        "JSON_OBJECTAGG": FunctionRule(supported=False),
        "JSON_ARRAY": FunctionRule(renderer=render_unsupported_json),
        "JSON_OBJECT": FunctionRule(renderer=render_unsupported_json),
        "JSON_EXTRACT": FunctionRule(renderer=render_unsupported_json),
        "JSON_VALUE": FunctionRule(renderer=render_unsupported_json),
        "JSON_SET": FunctionRule(renderer=render_unsupported_json),
        "JSON_INSERT": FunctionRule(renderer=render_unsupported_json),
        "JSON_REPLACE": FunctionRule(renderer=render_unsupported_json),
        "JSON_REMOVE": FunctionRule(renderer=render_unsupported_json),
        "SHA1": FunctionRule(supported=False),
        "SHA2": FunctionRule(supported=False),
        "POINT": FunctionRule(supported=False),
    }
