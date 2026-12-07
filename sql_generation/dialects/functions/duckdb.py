"""DuckDB function definitions."""

from .base import DialectFunctionMapper, FunctionRule


def _args(renderer, node): return [renderer.render_node(child) for child in node.children]


def _syntax_arg_value(renderer, node, index):
    child = node.children[index]
    while child.__class__.__name__ == "ParenthesizedNode":
        child = child.expression
    if child.__class__.__name__ == "LiteralNode":
        return str(child.value)
    return renderer._unquote_sql_value(renderer.render_node(child))


_MYSQL_TO_DUCKDB_FORMAT = {
    "%c": "%-m",
    "%e": "%-d",
    "%h": "%I",
    "%i": "%M",
    "%k": "%-H",
    "%l": "%-I",
    "%M": "%B",
    "%r": "%I:%M:%S %p",
    "%s": "%S",
    "%T": "%H:%M:%S",
    "%W": "%A",
}


def _duckdb_date_format(mysql_format):
    parts = []
    index = 0
    while index < len(mysql_format):
        if mysql_format[index] == "%" and index + 1 < len(mysql_format):
            token = mysql_format[index:index + 2]
            parts.append(_MYSQL_TO_DUCKDB_FORMAT.get(token, token))
            index += 2
            continue
        parts.append(mysql_format[index])
        index += 1
    return "".join(parts)


def render_if(r, n):
    a = _args(r, n); return f"CASE WHEN {a[0]} THEN {a[1]} ELSE {a[2]} END"


def render_convert(r, n):
    a = _args(r, n)
    target = r.normalize_cast_type(_syntax_arg_value(r, n, 1))
    if target == "TIME":
        return f"CAST(CAST({a[0]} AS TIMESTAMP) AS TIME)"
    return f"CAST({a[0]} AS {target})"


def render_extract(part): return lambda r, n: f"EXTRACT({part} FROM {_args(r,n)[0]})"


def render_date_format(r,n):
    a = _args(r, n)
    mysql_format = _syntax_arg_value(r, n, 1)
    duckdb_format = _duckdb_date_format(mysql_format)
    return f"STRFTIME({a[0]}, '{r._escape_string(duckdb_format)}')"


def render_datediff(r, n):
    a = _args(r, n)
    return f"DATE_DIFF('day', CAST({a[1]} AS DATE), CAST({a[0]} AS DATE))"


def render_locate(r,n):
    a=_args(r,n); return f"STRPOS({a[1]}, {a[0]})"
def render_div(r,n):
    a=_args(r,n); return f"TRUNC(({a[0]})::DOUBLE / NULLIF(({a[1]})::DOUBLE, 0))"
def render_text_integer(name):
    def render(r,n):
        a=_args(r,n); return f"{name}(CAST({a[0]} AS VARCHAR), CAST(TRUNC({a[1]}) AS BIGINT))"
    return render
def render_round(r,n):
    a=_args(r,n)
    return f"ROUND(CAST({a[0]} AS DOUBLE))" if len(a)==1 else f"ROUND(CAST({a[0]} AS DOUBLE), CAST(TRUNC({a[1]}) AS INTEGER))"
def render_mod(r,n):
    a=_args(r,n); return f"MOD(CAST({a[0]} AS DOUBLE), NULLIF(CAST({a[1]} AS DOUBLE), 0))"
def render_group_concat(r,n):
    a=_args(r,n); return f"STRING_AGG(CAST({a[0]} AS VARCHAR), ',')"
def render_cast_to(target): return lambda r,n: f"CAST({_args(r,n)[0]} AS {target})"


def render_time(r, n):
    value = _args(r, n)[0]
    return f"CAST(CAST({value} AS TIMESTAMP) AS TIME)"


def render_timediff(r,n):
    a=_args(r,n)
    return f"DATE_DIFF('second', CAST({a[1]} AS TIMESTAMP), CAST({a[0]} AS TIMESTAMP))"
def render_bit_aggregate(name): return lambda r,n: f"{name}(CAST(ROUND({_args(r,n)[0]}) AS BIGINT))"
def render_atan(r,n):
    a=_args(r,n)
    return f"ATAN(CAST({a[0]} AS DOUBLE))" if len(a)==1 else f"ATAN2(CAST({a[0]} AS DOUBLE), CAST({a[1]} AS DOUBLE))"
def render_log(r,n):
    a=_args(r,n); value=f"CAST({a[-1]} AS DOUBLE)"
    if len(a)==1: return f"CASE WHEN {value} > 0 THEN LN({value}) ELSE NULL END"
    base=f"CAST({a[0]} AS DOUBLE)"
    return f"CASE WHEN {value} > 0 AND {base} > 0 AND {base} <> 1 THEN LOG({base}, {value}) ELSE NULL END"
def render_keyword(k): return lambda r,n: k

class DuckDBFunctionMapper(DialectFunctionMapper):
    def is_repeatable(self, node):
        # DuckDB STRFTIME formats an explicit typed date/time input. Unlike
        # SQLite it has no implicit 'now' argument or localtime modifier.
        if node.name.upper() == "STRFTIME":
            return len(node.arguments) == 2
        return super().is_repeatable(node)

    rules = {
        "IFNULL":FunctionRule("COALESCE"), "IF":FunctionRule(renderer=render_if),
        "CONVERT":FunctionRule(renderer=render_convert), "CAST":FunctionRule(renderer=render_convert),
        "RAND":FunctionRule("RANDOM"), "POW":FunctionRule("POWER"),
        "STD":FunctionRule("STDDEV_SAMP"), "STDDEV":FunctionRule("STDDEV_SAMP"), "VARIANCE":FunctionRule("VAR_SAMP"),
        "GROUP_CONCAT":FunctionRule(renderer=render_group_concat), "LOCATE":FunctionRule(renderer=render_locate), "DIV":FunctionRule(renderer=render_div),
        "LEFT":FunctionRule(renderer=render_text_integer("LEFT")), "RIGHT":FunctionRule(renderer=render_text_integer("RIGHT")),
        "REPEAT":FunctionRule(renderer=render_text_integer("REPEAT")), "ROUND":FunctionRule(renderer=render_round), "MOD":FunctionRule(renderer=render_mod),
        "BIT_AND":FunctionRule(renderer=render_bit_aggregate("BIT_AND")), "BIT_OR":FunctionRule(renderer=render_bit_aggregate("BIT_OR")),
        "BIT_XOR":FunctionRule(renderer=render_bit_aggregate("BIT_XOR")), "ATAN":FunctionRule(renderer=render_atan), "LOG":FunctionRule(renderer=render_log),
        "DATE_FORMAT":FunctionRule(renderer=render_date_format), "STR_TO_DATE":FunctionRule(supported=False),
        "DATE":FunctionRule(renderer=render_cast_to("DATE")), "TIME":FunctionRule(renderer=render_time),
        "DATEDIFF":FunctionRule(renderer=render_datediff), "TIMEDIFF":FunctionRule(renderer=render_timediff),
        "YEAR":FunctionRule(renderer=render_extract("YEAR")), "MONTH":FunctionRule(renderer=render_extract("MONTH")),
        "DAY":FunctionRule(renderer=render_extract("DAY")), "DAYOFMONTH":FunctionRule(renderer=render_extract("DAY")),
        "DAYOFYEAR":FunctionRule(renderer=render_extract("DOY")), "HOUR":FunctionRule(renderer=render_extract("HOUR")),
        "MINUTE":FunctionRule(renderer=render_extract("MINUTE")), "SECOND":FunctionRule(renderer=render_extract("SECOND")),
        "SCHEMA":FunctionRule(renderer=render_keyword("CURRENT_SCHEMA")), "DATABASE":FunctionRule(renderer=render_keyword("CURRENT_DATABASE()")),
        "VERSION":FunctionRule(renderer=render_keyword("VERSION()")),
        "SHA2":FunctionRule(supported=False), "JSON_SET":FunctionRule(supported=False),
        "JSON_INSERT":FunctionRule(supported=False), "JSON_REPLACE":FunctionRule(supported=False), "JSON_REMOVE":FunctionRule(supported=False),
        "REGEXP_INSTR":FunctionRule(supported=False),
    }
