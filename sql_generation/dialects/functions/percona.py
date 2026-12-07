"""Percona function definitions."""

from .base import DialectFunctionMapper, FunctionRule
from .mysql_cast import render_cast


class PerconaFunctionMapper(DialectFunctionMapper):
    rules = {"CAST": FunctionRule(renderer=render_cast)}

