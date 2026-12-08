"""PostgreSQL target-function definitions and structural render rules."""

from .base import DialectFunctionMapper, FunctionRule


def _args(renderer, node):
    return [renderer.render_node(child) for child in node.children]


def _syntax_arg_value(renderer, node, index):
    child = node.children[index]
    while child.__class__.__name__ == "ParenthesizedNode":
        child = child.expression
    if child.__class__.__name__ == "LiteralNode":
        return str(child.value)
    return renderer._unquote_sql_value(renderer.render_node(child))


def render_locate(renderer, node):
    args = _args(renderer, node)
    return f"STRPOS({args[1]}, {args[0]})"


def render_regexp_like(renderer, node):
    args = _args(renderer, node)
    flags = _syntax_arg_value(renderer, node, 2).lower() if len(args) >= 3 else ""
    return f"({args[0]} {'~*' if 'i' in flags else '~'} {args[1]})"


def render_regexp_substr(renderer, node):
    args = _args(renderer, node)
    return f"SUBSTRING({args[0]} FROM {args[1]})"


def render_truncate(renderer, node):
    return f"TRUNC({', '.join(_args(renderer, node))})"


def render_convert(renderer, node):
    args = _args(renderer, node)
    target = renderer.normalize_cast_type(_syntax_arg_value(renderer, node, 1))
    expression = renderer._strip_clause_parentheses(args[0])
    return f"({expression})::{target}"


def render_date_format(renderer, node):
    value_sql = renderer.render_node(node.children[0])
    mysql_format = _syntax_arg_value(renderer, node, 1)
    pg_format = (
        mysql_format.replace("%Y", "YYYY").replace("%m", "MM")
        .replace("%d", "DD").replace("%H", "HH24")
        .replace("%i", "MI").replace("%s", "SS")
    )
    return f"TO_CHAR({value_sql}, '{renderer._escape_string(pg_format)}')"


def _timestamp_arg(sql):
    return f"({sql})::timestamp"


def render_date_part(part):
    def render(renderer, node):
        args = _args(renderer, node)
        return f"DATE_PART('{part}', {_timestamp_arg(args[0])})"
    return render


def render_dayofweek(renderer, node):
    args = _args(renderer, node)
    return f"(DATE_PART('dow', {_timestamp_arg(args[0])}) + 1)"


def render_dayofweek_zero_based(renderer, node):
    args = _args(renderer, node)
    return f"DATE_PART('dow', {args[0]})"


def render_dayname(renderer, node):
    args = _args(renderer, node)
    return f"TO_CHAR({_timestamp_arg(args[0])}, 'FMDay')"


def render_date(renderer, node):
    args = _args(renderer, node)
    return f"({args[0]})::date"


def render_datediff(renderer, node):
    args = _args(renderer, node)
    return f"(({args[0]})::date - ({args[1]})::date)"


def render_timediff(renderer, node):
    args = _args(renderer, node)
    return f"(({_timestamp_arg(args[0])})::time - ({_timestamp_arg(args[1])})::time)"


def render_timestampdiff(renderer, node):
    args = _args(renderer, node)
    unit = _syntax_arg_value(renderer, node, 0).upper()
    seconds_per_unit = {
        "SECOND": 1, "MINUTE": 60, "HOUR": 3600, "DAY": 86400,
        "WEEK": 604800,
    }
    difference = f"({_timestamp_arg(args[2])} - {_timestamp_arg(args[1])})"
    if unit in seconds_per_unit:
        divisor = seconds_per_unit[unit]
        return f"TRUNC(DATE_PART('epoch', {difference}) / {divisor})"
    if unit == "MONTH":
        return (
            f"TRUNC(DATE_PART('year', AGE({_timestamp_arg(args[2])}, {_timestamp_arg(args[1])})) * 12 "
            f"+ DATE_PART('month', AGE({_timestamp_arg(args[2])}, {_timestamp_arg(args[1])})))"
        )
    if unit == "YEAR":
        return f"TRUNC(DATE_PART('year', AGE({_timestamp_arg(args[2])}, {_timestamp_arg(args[1])})))"
    return f"DATE_PART('epoch', {difference})"


def _integer_arg(sql):
    return f"TRUNC(({sql})::numeric)::integer"


def render_left(renderer, node):
    args = _args(renderer, node)
    return f"LEFT(({args[0]})::text, {_integer_arg(args[1])})"


def render_right(renderer, node):
    args = _args(renderer, node)
    return f"RIGHT(({args[0]})::text, {_integer_arg(args[1])})"


def render_repeat(renderer, node):
    args = _args(renderer, node)
    return f"REPEAT(({args[0]})::text, {_integer_arg(args[1])})"


def render_round(renderer, node):
    args = _args(renderer, node)
    if len(args) == 1:
        return f"ROUND(({args[0]})::numeric)"
    return f"ROUND(({args[0]})::numeric, {_integer_arg(args[1])})"


def render_mod(renderer, node):
    args = _args(renderer, node)
    return f"MOD(({args[0]})::numeric, NULLIF(({args[1]})::numeric, 0))"


def render_div(renderer, node):
    args = _args(renderer, node)
    return (
        f"TRUNC(({args[0]})::numeric / "
        f"NULLIF(({args[1]})::numeric, 0))"
    )


def render_time(renderer, node):
    args = _args(renderer, node)
    return f"({_timestamp_arg(args[0])})::time"


def render_log(renderer, node):
    args = _args(renderer, node)
    if len(args) == 1:
        return f"LOG(({args[0]})::numeric)"
    return f"LOG(({args[0]})::numeric, ({args[1]})::numeric)"


def render_atan(renderer, node):
    args = _args(renderer, node)
    def as_double_precision(sql):
        normalized = " ".join(sql.lower().split())
        if normalized.endswith("::double precision") or normalized.endswith("::float8"):
            return sql
        return f"({sql})::double precision"

    if len(args) == 1:
        return f"ATAN({as_double_precision(args[0])})"
    return f"ATAN2({as_double_precision(args[0])}, {as_double_precision(args[1])})"


def render_bit_aggregate(function_name):
    def render(renderer, node):
        args = _args(renderer, node)
        # MariaDB rounds numeric inputs when coercing them for bit aggregates.
        return f"{function_name}(({args[0]})::bigint)"
    return render


class PostgreSQLFunctionMapper(DialectFunctionMapper):
    def is_repeatable(self, node):
        # These built-ins are repeatable for fixed arguments in the same
        # session. TO_CHAR and temporal series/extraction may depend on locale
        # or TimeZone, which the paired execution keeps unchanged. Arguments
        # are still visited independently, so RANDOM/NOW/UDF inputs fail.
        # Exact canonical names avoid treating qualified UDFs as built-ins.
        name = node.name.upper()
        if name == "GENERATE_SERIES":
            return len(node.arguments) in {2, 3, 4}
        if name == "TO_CHAR":
            return len(node.arguments) == 2
        if name == "DAYOFWEEK_ZERO_BASED":
            return len(node.arguments) == 1
        return super().is_repeatable(node)

    # Baseline names are ported from mysql_mapper.cc in the reverse direction.
    rules = {
        "LENGTH": FunctionRule("LENGTH"),
        "OCTET_LENGTH": FunctionRule("OCTET_LENGTH"), "CHAR_LENGTH": FunctionRule("CHAR_LENGTH"),
        "ABS": FunctionRule("ABS"),
        "LOWER": FunctionRule("LOWER"), "UPPER": FunctionRule("UPPER"),
        "LPAD": FunctionRule("LPAD"), "RPAD": FunctionRule("RPAD"),
        "LTRIM": FunctionRule("LTRIM"), "RTRIM": FunctionRule("RTRIM"),
        "SUBSTR": FunctionRule("SUBSTR"), "REPLACE": FunctionRule("REPLACE"),
        "REGEXP_REPLACE": FunctionRule("REGEXP_REPLACE"),
        "HEX": FunctionRule("TO_HEX"), "SIGN": FunctionRule("SIGN"),
        "CEILING": FunctionRule("CEILING"),
        "FLOOR": FunctionRule("FLOOR"), "SQRT": FunctionRule("SQRT"),
        "EXP": FunctionRule("EXP"), "LN": FunctionRule("LN"),
        "POW": FunctionRule("POWER"),
        "FORMAT": FunctionRule("TO_CHAR"), "QUOTE": FunctionRule("QUOTE_IDENT"),
        "REVERSE": FunctionRule("REVERSE"), "ASCII": FunctionRule("ASCII"),
        "MD5": FunctionRule("MD5"), "BIT_LENGTH": FunctionRule("BIT_LENGTH"),
        "AVG": FunctionRule("AVG"), "SUM": FunctionRule("SUM"),
        "MAX": FunctionRule("MAX"), "MIN": FunctionRule("MIN"),
        "VAR_SAMP": FunctionRule("VAR_SAMP"), "STDDEV_POP": FunctionRule("STDDEV_POP"),
        "STDDEV_SAMP": FunctionRule("STDDEV_SAMP"),
        "STD": FunctionRule("STDDEV_SAMP"), "VARIANCE": FunctionRule("VAR_SAMP"),
        "IFNULL": FunctionRule("COALESCE"), "SCHEMA": FunctionRule("CURRENT_SCHEMA"),
        "DATABASE": FunctionRule("CURRENT_DATABASE"),
        "LEFT": FunctionRule(renderer=render_left),
        "RIGHT": FunctionRule(renderer=render_right),
        "REPEAT": FunctionRule(renderer=render_repeat),
        "ROUND": FunctionRule(renderer=render_round),
        "MOD": FunctionRule(renderer=render_mod),
        "DIV": FunctionRule(renderer=render_div),
        "LOG": FunctionRule(renderer=render_log),
        "ATAN": FunctionRule(renderer=render_atan),
        "SHA1": FunctionRule(supported=False),
        "SHA2": FunctionRule(supported=False),
        "BIT_AND": FunctionRule(renderer=render_bit_aggregate("BIT_AND")),
        "BIT_OR": FunctionRule(renderer=render_bit_aggregate("BIT_OR")),
        "BIT_XOR": FunctionRule(renderer=render_bit_aggregate("BIT_XOR")),
        "LOCATE": FunctionRule(renderer=render_locate),
        "REGEXP_LIKE": FunctionRule(renderer=render_regexp_like),
        "REGEXP_SUBSTR": FunctionRule(renderer=render_regexp_substr),
        "TRUNCATE": FunctionRule(renderer=render_truncate),
        "CAST": FunctionRule(renderer=render_convert),
        "CONVERT": FunctionRule(renderer=render_convert),
        "DATE_FORMAT": FunctionRule(renderer=render_date_format),
        "DATE": FunctionRule(renderer=render_date),
        "TIME": FunctionRule(renderer=render_time),
        "YEAR": FunctionRule(renderer=render_date_part("year")),
        "MONTH": FunctionRule(renderer=render_date_part("month")),
        "DAY": FunctionRule(renderer=render_date_part("day")),
        "DAYOFMONTH": FunctionRule(renderer=render_date_part("day")),
        "DAYOFYEAR": FunctionRule(renderer=render_date_part("doy")),
        "DAYOFWEEK": FunctionRule(renderer=render_dayofweek),
        "DAYOFWEEK_ZERO_BASED": FunctionRule(renderer=render_dayofweek_zero_based),
        "SECOND": FunctionRule(renderer=render_date_part("second")),
        "MINUTE": FunctionRule(renderer=render_date_part("minute")),
        "HOUR": FunctionRule(renderer=render_date_part("hour")),
        "DAYNAME": FunctionRule(renderer=render_dayname),
        "DATEDIFF": FunctionRule(renderer=render_datediff),
        "TIMEDIFF": FunctionRule(renderer=render_timediff),
        "TIMESTAMPDIFF": FunctionRule(renderer=render_timestampdiff),
        "STR_TO_DATE": FunctionRule(supported=False),
    }
