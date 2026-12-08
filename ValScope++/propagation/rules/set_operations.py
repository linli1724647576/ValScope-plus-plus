"""Transfer rules for set_operations."""
from __future__ import annotations
from dataclasses import replace
from ast_nodes.set_operation_node import SetOperationNode
from ..semantic.groups import edge_role
from ..models import Requirement
from ..context import AnalysisContext

class SetOperationRules(AnalysisContext):

    def set_operation(self, parent, child, state):
        role = edge_role(parent, child)
        operator = parent.operator.upper()
        if state.domain != "relation":
            self.reject("unsupported_value_set_operation", parent, role)
        if len(parent.queries) != 2 or operator not in {
            "UNION", "UNION ALL", "INTERSECT", "INTERSECT ALL", "EXCEPT", "EXCEPT ALL",
        }:
            self.reject("unsupported_nary_set_operation", parent, role)
        if state.has_value_changes:
            self.guard_deterministic(parent)
            mutated_parent = self.mutated_numeric_outputs.index.nodes.get(self.index.paths[id(parent)])
            for column in state.value_columns:
                if (not isinstance(mutated_parent, SetOperationNode)
                        or not all(self.numeric_outputs.output(q, column) for q in parent.queries)
                        or not all(self.mutated_numeric_outputs.output(q, column)
                                   for q in mutated_parent.queries)):
                    self.reject("unproved_union_value_coercion", parent, role, (
                        Requirement("numeric_union_outputs", str(column), "unknown"),))
            self.requirements.append(Requirement("numeric_union_outputs",
                str(state.value_columns), "proved"))
            # Whole-row matching can change when values change. These
            # operations are allowed as exploratory comparisons, rather than
            # a proof that the final row/value relation must hold.
            if operator != "UNION ALL":
                self.requirements.append(Requirement("exploratory_value_set_operation",
                    operator + ": retain branch value direction; whole-row matching may change", "assumed"))
            sign = state.set_direction
            if role == "right" and operator in {"EXCEPT", "EXCEPT ALL"}:
                sign = -sign if sign is not None else None
            # Child single-row/group uniqueness is not global after merging
            # branches. Keep value direction; EXCEPT only reverses row sign.
            return self.set_window_outputs(parent, replace(state,
                set_direction=sign, key_columns=(), alignment="injective_rows"))
        self.guard_deterministic(parent)
        sign = state.set_direction
        if role == "right" and parent.operator.upper() in {"EXCEPT", "EXCEPT ALL"}:
            sign = -sign if sign is not None else None
        return self.set_window_outputs(parent, replace(
            state, set_direction=sign, alignment="identical_values"))

    def set_window_outputs(self, parent, state):
        columns = self.excluded_outputs(parent)
        # Allow window outputs through all supported whole-row set operations.
        # Keep rejecting independently excluded predicate projections, including
        # queries that also contain window outputs.
        if self.projections.outputs(parent) and parent.operator.upper() != "UNION ALL":
            self.reject("unsupported_projection_set_operation", parent)
        return replace(state, excluded_columns=columns)
