"""Transfer rules for equivalence."""
from __future__ import annotations
from dataclasses import replace
from ast_nodes.comparison_node import ComparisonNode
from ast_nodes.from_node import FromNode
from ast_nodes.join_node import JoinNode
from ast_nodes.logical_node import LogicalNode
from ast_nodes.select_node import SelectNode
from ast_nodes.set_operation_node import SetOperationNode
from ast_nodes.with_node import WithNode
from ..semantic.groups import edge_role
from ..utils import _state
from ..context import AnalysisContext

class EquivalenceRules(AnalysisContext):
    def equivalent_transfer(self, parent, child, state):
        """Compose identity without asking ancestors for monotonicity rules.

        Omitted values can still change. Check their semantic consumers and
        remap their output positions, even though both compared directions
        are None. CTE reference branching remains owned by ascend().
        """
        if isinstance(parent, SelectNode):
            if state.excluded_columns or self.excluded_outputs(parent):
                # Identity of compared positions is weaker than identity of
                # the full row: LIMIT ordered by an omitted value can still
                # pick a different row. Keep the existing guards here.
                self.guard_query(parent)
            else:
                self.windows.guard(parent)
                self.projections.guard(parent)
            return _state(alignment="identical_values",
                          excluded_columns=self.excluded_outputs(parent))
        if isinstance(parent, SetOperationNode):
            return self.set_window_outputs(parent, _state(alignment="identical_values"))
        if isinstance(parent, ComparisonNode):
            if state.excluded_columns and parent.operator.upper() not in {"EXISTS", "NOT EXISTS"}:
                reason = ("unsupported_projection_dependency" if self.projections.extra_outputs
                          else "unsupported_window_dependency")
                self.reject(reason, parent, edge_role(parent, child))
            return _state(domain="predicate")
        if isinstance(parent, LogicalNode):
            return _state(domain="predicate")
        if isinstance(parent, (JoinNode, FromNode)):
            return replace(state, domain="relation", value_columns=(), key_columns=(),
                           alignment="identical_values")
        if isinstance(parent, WithNode):
            return _state(alignment="identical_values",
                          excluded_columns=self.excluded_outputs(parent))
        # Scalar wrappers (including CASE and non-monotone functions) cannot
        # introduce a change when their input has been proved identical.
        return state
