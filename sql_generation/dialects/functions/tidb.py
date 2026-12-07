"""TiDB function definitions."""

from .base import DialectFunctionMapper, FunctionRule
from .mysql_cast import render_cast as render_mysql_cast


class TiDBFunctionMapper(DialectFunctionMapper):
    rules = {
        "CAST": FunctionRule(renderer=render_mysql_cast),
    }
