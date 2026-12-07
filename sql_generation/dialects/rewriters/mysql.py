"""MySQL-family AST rewriter."""

from .base import DialectRewriter


class MySQLRewriter(DialectRewriter):
    name = "MYSQL"
