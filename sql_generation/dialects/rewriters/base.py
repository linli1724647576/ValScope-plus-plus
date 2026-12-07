"""Base AST rewriter for dialect-specific structural changes."""

from __future__ import annotations


class DialectRewriter:
    name = "GENERIC"

    def rewrite(self, node):
        return node
