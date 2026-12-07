"""Vitess function support declarations."""

from .base import DialectFunctionMapper, FunctionRule


class VitessFunctionMapper(DialectFunctionMapper):
    rules = {
        "ST_ISVALIDDETAIL": FunctionRule(supported=False),
    }
