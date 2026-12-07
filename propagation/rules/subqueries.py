"""Transfer rules for subqueries."""
from __future__ import annotations
from ast_nodes.column_reference_node import ColumnReferenceNode
from ast_nodes.comparison_node import ComparisonNode
from ast_nodes.function_call_node import FunctionCallNode
from ast_nodes.select_node import SelectNode
from ast_nodes.with_node import WithNode
from ..semantic.bindings import ScopeBindings
from ..semantic.groups import edge_role
from ..models import Requirement
from ..semantic.output_lineage import is_window
from ..utils import _state
from ..context import AnalysisContext

class SubqueryRules(AnalysisContext):
    def scalar_subquery(self, query, state, owner):
        """A fixed singleton relation supplies a scalar with the same NULL policy."""
        while isinstance(query, WithNode):
            query = query.statement
        if (not isinstance(query, SelectNode) or len(query.projections) != 1
                or query.group_by_clause is not None or query.having is not None
                or state.set_direction is not None or state.value_columns != (0,)
                or state.excluded_columns):
            self.reject("unproved_scalar_subquery_shape", owner)
        if query.offset is not None:
            facts = self.proof.facts(query.offset)
            if facts.lower != 0 or facts.upper != 0:
                self.reject("unproved_scalar_subquery_shape", owner)
        limits = (query.limit, query.limit_clause)
        if any(l is not None for l in limits) and not self.redundant_aggregate_limit(query):
            self.reject("unproved_scalar_subquery_shape", owner)
        scope = ScopeBindings(query, self.ctes, self.index)
        aggregates = [n for n in self.scope_members(query.projections[0].expression)
                      if isinstance(n, FunctionCallNode) and not is_window(n)
                      and n.function.func_type == "aggregate"]
        if not aggregates:
            self.reject("unproved_scalar_subquery_shape", owner)
        for aggregate in aggregates:
            references = [n for arg in aggregate.arguments for n in self.scope_members(arg)
                          if isinstance(n, ColumnReferenceNode)]
            if references and not any(scope.resolve(n).scope == id(query) for n in references):
                self.reject("unproved_scalar_subquery_shape", owner)
        # Existing value contracts pair NULL with NULL: local MIN/MAX/AVG
        # swaps keep their input bag, COUNT is non-NULL, and aggregate value
        # composition already requires stable argument nullability.
        self.requirements.extend((Requirement("scalar_single_row", "one local global aggregate", "proved"),
                                  Requirement("scalar_null_policy", "preserved input value contract", "proved")))
        return _state(value_direction=state.direction_for(0), domain="scalar")

    def subquery(self, parent, child, state):
        role = edge_role(parent, child)
        if not parent.relation_context:
            owner = self.index.parent(parent)
            if isinstance(owner, ComparisonNode):
                if owner.operator.upper() in {">", ">=", "<", "<="}:
                    return self.scalar_subquery(parent.query, state, parent)
            elif type(owner).__name__ != "Quantified":
                return self.scalar_subquery(parent.query, state, parent)
        return state
