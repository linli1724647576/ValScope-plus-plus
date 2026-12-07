"""Conservative function rules for two SELECTs in one unchanged session.

Repeatability is independent of monotonicity and generation support. Each
argument is checked separately by the propagation walk. Unknown and qualified
function names fail closed; no rule is inferred from a UDF's short name.
"""

from ast_nodes.literal_node import LiteralNode


REPEATABLE_FUNCTIONS = frozenset('''
    COUNT MIN MAX AVG SUM VAR_POP VAR_SAMP VARIANCE STD STDDEV STDDEV_POP STDDEV_SAMP
    BIT_AND BIT_OR BIT_XOR
    ABS ROUND CEIL CEILING FLOOR TRUNC TRUNCATE SIGN MOD DIV POWER POW SQRT
    LOG LOG10 LN EXP PI SIN COS TAN ASIN ACOS ATAN ATAN2 DEGREES RADIANS
    CONCAT CONCAT_WS SUBSTRING SUBSTR SUBSTRING_INDEX LEFT RIGHT TRIM LTRIM RTRIM
    LOWER UPPER LENGTH CHAR_LENGTH CHARACTER_LENGTH OCTET_LENGTH REPLACE REPEAT
    REVERSE LOCATE STRPOS POSITION INSTR MD5 SHA1 SHA2
    CAST CONVERT COALESCE IF IFNULL NULLIF
    YEAR MONTH DAY DAYNAME DAYOFMONTH DAYOFWEEK DAYOFYEAR HOUR MINUTE SECOND EXTRACT
    DATE_ADD DATE_SUB ADDDATE SUBDATE DATEDIFF TIMEDIFF TIMESTAMPDIFF DATE_DIFF
    DATE_FORMAT STR_TO_DATE
    DATABASE SCHEMA VERSION CURRENT_DATABASE CURRENT_SCHEMA SQLITE_VERSION
'''.split())

# SQLite's date/time functions interpret 'now', missing arguments and certain
# modifiers as clock or environment inputs. Shared rules only prove static
# literal calls; DB-specific mappers can accept typed column arguments.
DATE_TIME_FUNCTIONS = frozenset({'DATE', 'TIME', 'DATETIME', 'STRFTIME', 'JULIANDAY', 'UNIXEPOCH'})
_DYNAMIC_DATE_WORDS = {'now', 'today', 'tomorrow', 'yesterday', 'localtime', 'utc',
                       'current_timestamp', 'current_date', 'current_time'}


def repeatable_function(node):
    name = node.name.upper()
    if name in {'CAST', 'CONVERT'} and len(node.arguments) == 2:
        source, target = node.arguments
        if (isinstance(source, LiteralNode) and isinstance(target, LiteralNode)
                and any(word in str(target.value).upper() for word in ('DATE', 'TIME'))
                and str(source.value).strip().lower() in _DYNAMIC_DATE_WORDS):
            return False
    if name in DATE_TIME_FUNCTIONS:
        args = node.arguments
        minimum = 2 if name == 'STRFTIME' else 1
        return len(args) >= minimum and all(
            isinstance(arg, LiteralNode) and str(arg.value).strip().lower() not in _DYNAMIC_DATE_WORDS
            for arg in args)
    return name in REPEATABLE_FUNCTIONS
