"""PolarDB AST rewriter."""

from .base import DialectRewriter


class PolarDBRewriter(DialectRewriter):
    name = "POLARDB"
