"""PolarDB function definitions."""

from .base import DialectFunctionMapper, FunctionRule


def render_cast(renderer, node):
    args = [renderer.render_node(child) for child in node.children]
    target = renderer._unquote_sql_value(args[1]).upper().strip()
    base, separator, parameters = target.partition("(")
    base = base.strip()
    if base == "NUMERIC":
        # CN accepts NUMERIC but quotes it when pushing CAST to DN. DECIMAL
        # is accepted on both paths; retain precision, scale and defaults.
        target = "DECIMAL" + separator + parameters
    elif base == "VARCHAR":
        target = "CHAR" + separator + parameters
    elif base in {"BOOLEAN", "BOOL"}:
        # MySQL-compatible BOOLEAN is an integer alias, not a truth test.
        target = "SIGNED"
    elif base == "BIT":
        # BIT values use the binary family in this dialect. Do not turn a
        # bit count into BINARY(n), whose parameter counts bytes, not bits.
        target = "BINARY"
    return f"CAST({args[0]} AS {target})"


class PolarDBFunctionMapper(DialectFunctionMapper):
    rules = {"CAST": FunctionRule(renderer=render_cast)}

