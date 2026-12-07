"""Percona AST rewriter."""

from .base import DialectRewriter


class PerconaRewriter(DialectRewriter):
    name = "PERCONA"
