"""CrateDB function mappings."""

import re

from .base import DialectFunctionMapper, FunctionRule


def _date_part(part):
    return lambda r, n: f"EXTRACT({part} FROM CAST({r.render_node(n.children[0])} AS TIMESTAMP))"


def _dayofweek(r, n):
    expression = r.render_node(n.children[0])
    # CrateDB numbers Monday as 1 and Sunday as 7; MySQL numbers Sunday as 1.
    return f"((EXTRACT(dow FROM CAST({expression} AS TIMESTAMP)) % 7) + 1)"


def _extract(r, n):
    """Render the parser's dynamic EXTRACT node using CrateDB syntax."""
    if len(n.children) != 2:
        return None
    part = r._unquote_sql_value(r.render_node(n.children[0])).strip().upper()
    if not re.fullmatch(r"[A-Z_][A-Z0-9_]*", part):
        return None
    expression = r.render_node(n.children[1])
    return f"EXTRACT({part} FROM {expression})"


def _date(r, n):
    return f"CAST({r.render_node(n.children[0])} AS DATE)"


def _current_schema(r, n):
    return "CURRENT_SCHEMA"


def _current_user(r, n):
    return "CURRENT_USER"


def _convert(r, n):
    value = r.render_node(n.children[0])
    target = r.normalize_cast_type(
        r._unquote_sql_value(r.render_node(n.children[1]))
    )
    return f"CAST({value} AS {target})"


def _date_format(r, n):
    if len(n.children) < 2:
        return None

    first, second = n.children[:2]

    # Generated ASTs use the shared MySQL argument order (value, format),
    # while a CrateDB query that has already been rendered uses
    # DATE_FORMAT(format, value).  Materialization reparses the rendered
    # query, so recognize the canonical order before applying the conversion
    # again.  A format argument is generated as a literal containing ``%``;
    # this also avoids relying on parser-specific metadata.
    first_value = getattr(first, "value", None)
    canonical_order = (
        first.__class__.__name__ == "LiteralNode"
        and isinstance(first_value, str)
        and "%" in first_value
    )
    if canonical_order:
        format_sql = r.render_node(first)
        value_sql = r.render_node(second)
        function = getattr(second, "function", None)
        function_name = str(getattr(function, "name", "")).upper()
        if function_name != "CAST":
            value_sql = f"CAST({value_sql} AS TIMESTAMP)"
        return f"DATE_FORMAT({format_sql}, {value_sql})"

    value = r.render_node(first)
    format_sql = r.render_node(second)
    return f"DATE_FORMAT({format_sql}, CAST({value} AS TIMESTAMP))"


def _truncate(r, n):
    args = [r.render_node(child) for child in n.children]
    return f"TRUNC({', '.join(args)})"


def _trim(r, n):
    args = [r.render_node(child) for child in n.children]
    if len(args) == 1:
        return f"TRIM({args[0]})"
    if len(args) == 3:
        mode = r._unquote_sql_value(args[2]).strip().upper()
        if mode in {"BOTH", "LEADING", "TRAILING"}:
            # CrateDB uses TRIM(string, characters, mode).
            return f"TRIM({args[0]}, {args[1]}, {args[2]})"
    # The shared MySQL form supplies trim characters before the string.
    return f"TRIM({args[-1]}, {args[0]}, 'BOTH')"


def _log(r, n):
    args = [r.render_node(child) for child in n.children]
    if len(args) == 1:
        # MySQL LOG(x) is the natural logarithm; CrateDB LOG(x) is base 10.
        return f"LN({args[0]})"
    if len(args) == 2:
        # MySQL LOG(base, value), CrateDB LOG(value, base).
        return f"LOG({args[1]}, {args[0]})"
    return None


def _variance_samp(r, n):
    if not n.children:
        return None
    value = r.render_node(n.children[0])
    distinct = "DISTINCT " if getattr(n, "distinct", False) else ""
    count = f"COUNT({distinct}{value})"
    variance = f"VARIANCE({distinct}{value})"
    return f"(({variance} * {count}) / NULLIF({count} - 1, 0))"


def _dayname(r, n):
    value = r.render_node(n.children[0])
    return f"DATE_FORMAT('%W', CAST({value} AS TIMESTAMP))"


def _datediff(r, n):
    left, right = (r.render_node(child) for child in n.children[:2])
    return (
        f"FLOOR(EXTRACT(EPOCH FROM (CAST({left} AS TIMESTAMP) - "
        f"CAST({right} AS TIMESTAMP))) / 86400)"
    )


def _atan(r, n):
    args = [r.render_node(child) for child in n.children]
    if len(args) == 1:
        return f"ATAN(CAST({args[0]} AS DOUBLE PRECISION))"
    return (
        f"ATAN2(CAST({args[0]} AS DOUBLE PRECISION), "
        f"CAST({args[1]} AS DOUBLE PRECISION))"
    )


def _div(r, n):
    left, right = (r.render_node(child) for child in n.children[:2])
    # MySQL DIV truncates toward zero; FLOOR is incorrect for negative values.
    return f"TRUNC(({left}) / NULLIF(({right}), 0))"


class CrateDBFunctionMapper(DialectFunctionMapper):
    name = "CRATEDB"
    rules = {
        "EXTRACT": FunctionRule(renderer=_extract),
        "DATE": FunctionRule(renderer=_date),
        "DAY": FunctionRule(renderer=_date_part("day")),
        "DAYOFMONTH": FunctionRule(renderer=_date_part("day")),
        "DAYOFYEAR": FunctionRule(renderer=_date_part("doy")),
        "DAYOFWEEK": FunctionRule(renderer=_dayofweek),
        "HOUR": FunctionRule(renderer=_date_part("hour")),
        "MINUTE": FunctionRule(renderer=_date_part("minute")),
        "SECOND": FunctionRule(renderer=_date_part("second")),
        "MONTH": FunctionRule(renderer=_date_part("month")),
        "QUARTER": FunctionRule(renderer=_date_part("quarter")),
        "WEEK": FunctionRule(renderer=_date_part("week")),
        "YEAR": FunctionRule(renderer=_date_part("year")),
        "STD": FunctionRule(target_name="STDDEV_POP"),
        "STDDEV": FunctionRule(target_name="STDDEV_POP"),
        "STDDEV_POP": FunctionRule(target_name="STDDEV_POP"),
        "STDDEV_SAMP": FunctionRule(target_name="STDDEV_SAMP"),
        "VAR_POP": FunctionRule(target_name="VARIANCE"),
        "VAR_SAMP": FunctionRule(renderer=_variance_samp),
        "VARIANCE": FunctionRule(target_name="VARIANCE"),
        "LOG": FunctionRule(renderer=_log),
        "LOG10": FunctionRule(target_name="LOG"),
        "RAND": FunctionRule(target_name="RANDOM"),
        "POW": FunctionRule(target_name="POWER"),
        "CEIL": FunctionRule(target_name="CEILING"),
        "IFNULL": FunctionRule(target_name="COALESCE"),
        "CAST": FunctionRule(renderer=_convert),
        "CONVERT": FunctionRule(renderer=_convert),
        "DATE_FORMAT": FunctionRule(renderer=_date_format),
        "TRUNCATE": FunctionRule(renderer=_truncate),
        "TRIM": FunctionRule(renderer=_trim),
        "DAYNAME": FunctionRule(renderer=_dayname),
        "DATEDIFF": FunctionRule(renderer=_datediff),
        "ATAN": FunctionRule(renderer=_atan),
        "DIV": FunctionRule(renderer=_div),
        "DATABASE": FunctionRule(renderer=_current_schema),
        "SCHEMA": FunctionRule(renderer=_current_schema),
        "USER": FunctionRule(renderer=_current_user),
        "CURRENT_USER": FunctionRule(renderer=_current_user),
        # CrateDB has no aggregate equivalents for these MySQL functions.
        "BIT_AND": FunctionRule(supported=False),
        "BIT_OR": FunctionRule(supported=False),
        "BIT_XOR": FunctionRule(supported=False),
        "COLLECT_SET": FunctionRule(supported=False),
        "COLLECTION_SUM": FunctionRule(supported=False),
        "STR_TO_DATE": FunctionRule(supported=False),
        # CrateDB has no DATE_ADD/DATE_SUB family and its INTERVAL syntax is
        # not representable by the shared parser for generated dynamic units.
        "DATE_ADD": FunctionRule(supported=False),
        "ADDDATE": FunctionRule(supported=False),
        "DATE_SUB": FunctionRule(supported=False),
        "SUBDATE": FunctionRule(supported=False),
        "TIMESTAMPDIFF": FunctionRule(supported=False),
        "GROUP_CONCAT": FunctionRule(supported=False),
        "JSON_ARRAYAGG": FunctionRule(supported=False),
        "JSON_OBJECTAGG": FunctionRule(supported=False),
        "SUBSTRING_INDEX": FunctionRule(supported=False),
        "QUOTE": FunctionRule(supported=False),
        "JSON_ARRAY": FunctionRule(supported=False),
        "JSON_OBJECT": FunctionRule(supported=False),
        "JSON_EXTRACT": FunctionRule(supported=False),
        "JSON_VALUE": FunctionRule(supported=False),
        "JSON_SET": FunctionRule(supported=False),
        "JSON_INSERT": FunctionRule(supported=False),
        "JSON_REPLACE": FunctionRule(supported=False),
        "JSON_REMOVE": FunctionRule(supported=False),
        "CUME_DIST": FunctionRule(supported=False),
        "PERCENT_RANK": FunctionRule(supported=False),
        "REGEXP_SUBSTR": FunctionRule(supported=False),
        "TIMEDIFF": FunctionRule(supported=False),
        "TIME": FunctionRule(supported=False),
        "SUM_DISTINCT": FunctionRule(supported=False),
        "NTILE": FunctionRule(supported=False),
        "SHA2": FunctionRule(supported=False),
    }
