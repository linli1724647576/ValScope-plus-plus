"""AliSQL AST rewriter."""

from .base import DialectRewriter


class AliSQLRewriter(DialectRewriter):
    name = "ALISQL"
