"""Function support and rendering rules owned by a target dialect."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, Optional


FunctionRenderer = Callable[[object, object], str]


@dataclass(frozen=True)
class FunctionRule:
    target_name: Optional[str] = None
    renderer: Optional[FunctionRenderer] = None
    supported: bool = True


class DialectFunctionMapper:
    """Resolve function names, support flags, and structural render rules."""

    rules: dict[str, FunctionRule] = {}

    def get_rule(self, function_name: str) -> FunctionRule | None:
        return self.rules.get(str(function_name).upper())

    def function_name(self, function_name: str) -> str:
        rule = self.get_rule(function_name)
        return rule.target_name if rule and rule.target_name else function_name

    def render(self, renderer, node) -> str | None:
        rule = self.get_rule(node.function.name)
        if rule and not rule.supported:
            if node.children:
                return renderer.render_node(node.children[0])
            return "NULL"
        if rule and rule.renderer:
            return rule.renderer(renderer, node)
        return None

    def is_supported(self, function_name: str) -> bool:
        rule = self.get_rule(function_name)
        return rule is None or rule.supported

    def is_repeatable(self, node) -> bool:
        """Same values for the same inputs across a pair in one fixed session.

        Does not imply monotonicity, absence of SQL errors, or SQL support.
        The caller must check nested calls too. Unknown functions are refused.
        """
        from .repeatability import repeatable_function

        return repeatable_function(node)
