"""CrateDB AST rewriter."""

from .base import DialectRewriter


class CrateDBRewriter(DialectRewriter):
    name = "CRATEDB"

    def rewrite(self, node):
        # CROSS JOIN never accepts an ON predicate in CrateDB. Dropping the
        # predicate preserves valid CROSS JOIN syntax; predicate pushdown is
        # intentionally left to the generator for now.
        self._rewrite_deep(node, set())
        return node

    def _rewrite_deep(self, node, seen):
        if node is None or id(node) in seen:
            return
        seen.add(id(node))
        if str(getattr(node, "kind", "")).upper().startswith("CROSS"):
            node.condition = None
        for attr in ("children", "joins", "queries", "parsed_relations", "parsed_ctes"):
            for child in getattr(node, attr, []) or []:
                self._rewrite_deep(child, seen)
        for attr in ("from_clause", "relation", "statement", "select", "query", "condition"):
            self._rewrite_deep(getattr(node, attr, None), seen)
        for cte in getattr(node, "ctes", []) or []:
            if isinstance(cte, tuple):
                for item in cte:
                    if hasattr(item, "__dict__"):
                        self._rewrite_deep(item, seen)
