"""Transfer rules for predicates."""
from __future__ import annotations
from dataclasses import replace
from ast_nodes.subquery_node import SubqueryNode
from ..semantic.groups import edge_role
from ..utils import _state
from ..context import AnalysisContext

class PredicateRules(AnalysisContext):
    def comparison(self, parent, child, state):
        op = parent.operator.upper()
        role = edge_role(parent, child)
        if (state.domain == "relation" and op in {">", ">=", "<", "<="}
                and not getattr(child, "quantifier", "")):
            query = child.query if isinstance(child, SubqueryNode) else child
            state = self.scalar_subquery(query, state, parent)
        if state.domain == "relation":
            # Existence consumes row presence only, including when the
            # subquery changes both row presence and projected values.
            if op in {"EXISTS", "NOT EXISTS"}:
                sign = state.set_direction
                return _state(-sign if sign is not None and op == "NOT EXISTS" else sign,
                              domain="predicate")
            if state.excluded_columns and op not in {"EXISTS", "NOT EXISTS"}:
                reason = ("unsupported_projection_dependency" if self.projections.extra_outputs
                          else "unsupported_window_dependency")
                self.reject(reason, parent, role)
            if state.has_value_changes:
                self.reject("unsupported_predicate_subquery_value", parent, role)
            quantifier = getattr(child, "quantifier", "").upper()
            if quantifier:
                if quantifier not in {"ANY", "ALL"}:
                    self.reject("unsupported_quantifier", parent, role)
                reverse = quantifier == "ALL"
            elif op in {"EXISTS", "NOT EXISTS"}:
                reverse = op == "NOT EXISTS"
            elif op in {"IN", "NOT IN"} and role != "left":
                reverse = op == "NOT IN"
            else:
                self.reject("unsupported_scalar_subquery", parent, role)
            direction = state.set_direction
            if reverse and direction is not None:
                direction = -direction
            return _state(direction, domain="predicate")
        if state.domain != "scalar" or state.set_direction is not None:
            self.reject("unsupported_comparison_input", parent, role)
        if op not in {">", ">=", "<", "<="}:
            self.reject("unsupported_value_comparison", parent, role)
        factor = 1 if op in {">", ">="} else -1
        if role == "right":
            factor *= -1
        return _state(state.value_direction * factor if state.has_value_changes else None,
                      domain="predicate")

    def logical(self, parent, child, state):
        role = edge_role(parent, child)
        if state.domain != "predicate":
            self.reject("unsupported_logical_input", parent, role)
        if parent.operator.upper() not in {"NOT", "AND", "OR"}:
            self.reject("unsupported_logical_operator", parent, role)
        sign = state.set_direction
        if parent.operator.upper() == "NOT":
            sign = -sign if sign is not None else None
        return replace(state, set_direction=sign)
