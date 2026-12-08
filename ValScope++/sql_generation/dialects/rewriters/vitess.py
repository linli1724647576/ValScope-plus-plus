"""Vitess AST rewriter."""

from .base import DialectRewriter


class VitessRewriter(DialectRewriter):
    name = "VITESS"
