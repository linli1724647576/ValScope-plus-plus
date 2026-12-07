"""OceanBase AST rewriter."""

from .base import DialectRewriter


class OceanBaseRewriter(DialectRewriter):
    name = "OCEANBASE"
