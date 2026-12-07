"""SQLite function definitions and safe structural render rules."""

from .base import DialectFunctionMapper, FunctionRule


def _args(renderer, node):
    return [renderer.render_node(child) for child in node.children]


def _normalize_cast_target(target):
    normalized = " ".join(str(target or "").upper().strip().split())
    base = normalized.split("(", 1)[0].strip()
    integer_base = base.removesuffix(" UNSIGNED").removesuffix(" SIGNED")

    if integer_base in {
        "TINYINT", "SMALLINT", "MEDIUMINT", "INT", "INTEGER", "BIGINT",
    } or base in {"SIGNED", "UNSIGNED", "BOOLEAN", "BOOL"}:
        return "INTEGER"
    if base in {"FLOAT", "DOUBLE", "DOUBLE PRECISION", "REAL"}:
        return "REAL"
    if base in {"DECIMAL", "NUMERIC"}:
        return "NUMERIC"
    if base in {
        "CHAR", "VARCHAR", "NCHAR", "NVARCHAR", "STRING", "TEXT",
        "TINYTEXT", "MEDIUMTEXT", "LONGTEXT", "ENUM", "SET",
        "DATE", "DATETIME", "TIMESTAMP", "TIME", "JSON", "JSONB",
    }:
        return "TEXT"
    if base in {"BINARY", "VARBINARY", "BLOB", "TINYBLOB", "MEDIUMBLOB",
                "LONGBLOB", "BYTEA", "BIT"}:
        return "BLOB"
    return normalized


def render_if(renderer, node):
    args = _args(renderer, node)
    return f"CASE WHEN {args[0]} THEN {args[1]} ELSE {args[2]} END"


def render_convert(renderer, node):
    args = _args(renderer, node)
    target = _normalize_cast_target(renderer._unquote_sql_value(args[1]))
    return f"CAST({args[0]} AS {target})"


def render_extract(format_code):
    return lambda r, n: f"CAST(STRFTIME('{format_code}', {_args(r, n)[0]}) AS INTEGER)"


def render_dayofweek(renderer, node):
    return f"CAST(STRFTIME('%w', {_args(renderer, node)[0]}) AS INTEGER) + 1"


def render_dayname(renderer, node):
    arg = _args(renderer, node)[0]
    return (
        f"CASE STRFTIME('%w', {arg}) WHEN '0' THEN 'Sunday' WHEN '1' THEN 'Monday' "
        "WHEN '2' THEN 'Tuesday' WHEN '3' THEN 'Wednesday' WHEN '4' THEN 'Thursday' "
        "WHEN '5' THEN 'Friday' WHEN '6' THEN 'Saturday' END"
    )


def render_date_format(renderer, node):
    args = _args(renderer, node)
    return f"STRFTIME({args[1]}, {args[0]})"


def render_datediff(renderer, node):
    args = _args(renderer, node)
    return f"CAST(JULIANDAY({args[0]}) - JULIANDAY({args[1]}) AS INTEGER)"


def render_timediff(renderer, node):
    args = _args(renderer, node)
    return f"CAST((JULIANDAY('1970-01-01 ' || {args[0]}) - JULIANDAY('1970-01-01 ' || {args[1]})) * 86400 AS INTEGER)"


def render_locate(renderer, node):
    args = _args(renderer, node)
    return f"INSTR({args[1]}, {args[0]})"


def render_left(renderer, node):
    args = _args(renderer, node)
    return f"SUBSTR(CAST({args[0]} AS TEXT), 1, CAST({args[1]} AS INTEGER))"


def render_right(renderer, node):
    args = _args(renderer, node)
    return f"SUBSTR(CAST({args[0]} AS TEXT), -CAST({args[1]} AS INTEGER))"


def render_repeat(renderer, node):
    args = _args(renderer, node)
    return f"REPLACE(HEX(ZEROBLOB(CAST({args[1]} AS INTEGER))), '00', CAST({args[0]} AS TEXT))"


def render_div(renderer, node):
    args = _args(renderer, node)
    return f"CAST(({args[0]}) / NULLIF(({args[1]}), 0) AS INTEGER)"


def render_atan(renderer, node):
    args = _args(renderer, node)
    if len(args) == 1:
        return f"ATAN({args[0]})"
    return f"ATAN2({args[0]}, {args[1]})"


def render_keyword(keyword):
    return lambda renderer, node: keyword


class SQLiteFunctionMapper(DialectFunctionMapper):
    rules = {
        "IFNULL": FunctionRule("COALESCE"), "IF": FunctionRule(renderer=render_if),
        "CONVERT": FunctionRule(renderer=render_convert), "CAST": FunctionRule(renderer=render_convert),
        "RAND": FunctionRule("RANDOM"), "POW": FunctionRule("POWER"),
        "CHAR_LENGTH": FunctionRule("LENGTH"),
        "CEILING": FunctionRule("CEIL"), "TRUNCATE": FunctionRule("TRUNC"),
        "ATAN": FunctionRule(renderer=render_atan),
        "LOCATE": FunctionRule(renderer=render_locate), "LEFT": FunctionRule(renderer=render_left),
        "RIGHT": FunctionRule(renderer=render_right), "REPEAT": FunctionRule(renderer=render_repeat),
        "DIV": FunctionRule(renderer=render_div), "DATE_FORMAT": FunctionRule(renderer=render_date_format),
        "DATE": FunctionRule("DATE"), "TIME": FunctionRule("TIME"),
        "YEAR": FunctionRule(renderer=render_extract("%Y")), "MONTH": FunctionRule(renderer=render_extract("%m")),
        "DAY": FunctionRule(renderer=render_extract("%d")), "DAYOFMONTH": FunctionRule(renderer=render_extract("%d")),
        "DAYOFYEAR": FunctionRule(renderer=render_extract("%j")), "HOUR": FunctionRule(renderer=render_extract("%H")),
        "DAYOFWEEK": FunctionRule(renderer=render_dayofweek), "DAYNAME": FunctionRule(renderer=render_dayname),
        "MINUTE": FunctionRule(renderer=render_extract("%M")), "SECOND": FunctionRule(renderer=render_extract("%S")),
        "DATEDIFF": FunctionRule(renderer=render_datediff), "TIMEDIFF": FunctionRule(renderer=render_timediff),
        "GROUP_CONCAT": FunctionRule("GROUP_CONCAT"),
        "SCHEMA": FunctionRule(renderer=render_keyword("'main'")),
        "DATABASE": FunctionRule(renderer=render_keyword("'main'")),
        "VERSION": FunctionRule(renderer=render_keyword("SQLITE_VERSION()")),
        "REVERSE": FunctionRule(supported=False),
        "STD": FunctionRule(supported=False), "STDDEV": FunctionRule(supported=False),
        "STDDEV_POP": FunctionRule(supported=False), "STDDEV_SAMP": FunctionRule(supported=False),
        "VARIANCE": FunctionRule(supported=False), "VAR_POP": FunctionRule(supported=False), "VAR_SAMP": FunctionRule(supported=False),
        "BIT_AND": FunctionRule(supported=False), "BIT_OR": FunctionRule(supported=False), "BIT_XOR": FunctionRule(supported=False),
        "MD5": FunctionRule(supported=False), "SHA1": FunctionRule(supported=False), "SHA2": FunctionRule(supported=False), "STR_TO_DATE": FunctionRule(supported=False),
        "REGEXP_INSTR": FunctionRule(supported=False), "REGEXP_SUBSTR": FunctionRule(supported=False),
    }
