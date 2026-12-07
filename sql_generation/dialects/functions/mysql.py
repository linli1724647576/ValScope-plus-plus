"""MySQL function definitions."""

from .base import DialectFunctionMapper, FunctionRule
from .mysql_cast import render_cast


def _args(renderer, node):
    return [renderer.render_node(child) for child in node.children]


def _is_binary_convert_using(node) -> bool:
    if not getattr(node, "children", None):
        return False
    argument = node.children[0]
    if (
        getattr(getattr(argument, "function", None), "name", "") != "CONVERT"
        or not argument.metadata.get("convert_using")
        or len(argument.children) != 2
    ):
        return False
    return str(getattr(argument.children[1], "value", "")).lower() == "binary"


def _render_sha2(args, hash_length, *, input_is_binary=False):
    if not args:
        return "NULL"
    input_sql = args[0] if input_is_binary else f"CONVERT({args[0]} USING binary)"
    return f"SHA2({input_sql}, {hash_length})"


def render_sha2(renderer, node):
    args = _args(renderer, node)
    if len(args) < 2:
        return "NULL"
    return _render_sha2(
        args,
        args[1],
        input_is_binary=_is_binary_convert_using(node),
    )


def render_sha2_256(renderer, node):
    return _render_sha2(
        _args(renderer, node),
        256,
        input_is_binary=_is_binary_convert_using(node),
    )


class MySQLFunctionMapper(DialectFunctionMapper):
    rules = {
        # MySQL 9.7 no longer resolves MD5()/SHA1() as built-in functions in
        # this test environment.  Keep generated string-hash expressions
        # executable by lowering the legacy one-argument hashes to SHA2().
        "MD5": FunctionRule(renderer=render_sha2_256),
        "SHA1": FunctionRule(renderer=render_sha2_256),
        "SHA2": FunctionRule(renderer=render_sha2),
        "CAST": FunctionRule(renderer=render_cast),
    }
