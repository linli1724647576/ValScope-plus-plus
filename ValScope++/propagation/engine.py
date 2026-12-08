"""Bottom-up group traversal, CTE composition and rule dispatch."""
from __future__ import annotations
from dataclasses import replace
from ast_nodes.arithmetic_node import ArithmeticNode
from ast_nodes.comparison_node import ComparisonNode
from ast_nodes.from_node import FromNode
from ast_nodes.function_call_node import FunctionCallNode
from ast_nodes.join_node import JoinNode
from ast_nodes.logical_node import LogicalNode
from ast_nodes.parenthesized_node import ParenthesizedNode
from ast_nodes.select_node import SelectNode
from ast_nodes.set_operation_node import SetOperationNode
from ast_nodes.subquery_node import SubqueryNode
from ast_nodes.with_node import WithNode
from contracts.mutation import MutationType
from .semantic.bindings import BindingError
from .semantic.groups import edge_role
from .models import PropagationResult, PropagationStep, Rejection, Requirement
from .semantic.output_lineage import WindowDependency
from .utils import _Reject, _state, _value_effects
from .rules.local import LocalRules
from .rules.limit import LimitRules
from .rules.joins import JoinRules
from .rules.predicates import PredicateRules
from .rules.subqueries import SubqueryRules
from .rules.expressions import ExpressionRules
from .rules.query import QueryRules
from .rules.aggregation import AggregationRules
from .rules.equivalence import EquivalenceRules
from .rules.set_operations import SetOperationRules
from .proof.independence import IndependenceProofs
from .proof.window_stability import WindowStabilityProofs

class AnalysisEngine(
    LocalRules, LimitRules, JoinRules, PredicateRules, SubqueryRules,
    ExpressionRules, QueryRules, AggregationRules, EquivalenceRules,
    SetOperationRules, IndependenceProofs, WindowStabilityProofs,
):
    """Compose rule families over one candidate's shared AnalysisContext."""

    def run(self):
        target = self.index.nodes.get(self.mutation.node_path)
        if target is None:
            return PropagationResult(False, None, (), Rejection(
                "invalid_mutation_path", self.mutation.node_path, None, "local"))
        group = self.index.group(target)
        incoming = _state()
        try:
            if self.ctes.recursive:
                self.reject("unsupported_recursive_cte", self.ctes.recursive[0], "cte")
            if id(target) not in self.ctes.live:
                # An unreachable definition cannot change the final result.
                self.guard_deterministic(self.mutation.original_ast)
                state = _state(alignment="identical_values",
                               excluded_columns=self.windows.outputs(self.mutation.original_ast))
                self.trace.append(PropagationStep(group.group_id, group.kind, group.root_path,
                    "cte_definition", "unused_cte", incoming, state))
                return PropagationResult(True, state, tuple(self.trace))
            ignored = self.in_excluded_projection(target)
            direction = None if ignored else self.local_direction(target)
            if ignored:
                incoming = _state(domain="scalar")
            elif self.mutation.mutation_type == MutationType.VALUE:
                self.validate_local_value(target)
                incoming = _state(value_direction=direction, domain="scalar")
            else:
                owner = self.index.parent(target)
                predicate_slot = owner is not None and (
                    isinstance(owner, SelectNode) and edge_role(owner, target) in {"where", "having"}
                    or isinstance(owner, JoinNode) and target is owner.condition)
                domain = "predicate" if isinstance(target, (ComparisonNode, LogicalNode)) or predicate_slot else "relation"
                incoming = _state(set_direction=direction, domain=domain)
            node, state = target, incoming
            if isinstance(node, SelectNode):
                state = self.query_local(node, state)
            if isinstance(node, (SetOperationNode, JoinNode)):
                self.guard_deterministic(node)
                state = replace(state, alignment="identical_values")
                if isinstance(node, SetOperationNode):
                    state = self.set_window_outputs(node, state)
            state = self.ascend(node, state, incoming, group)
            if state.is_unchanged:
                self.guard_deterministic(self.mutation.original_ast)
                root = self.mutation.original_ast
                owner = self.index.group(root)
                self.trace.append(PropagationStep(owner.group_id, owner.kind, owner.root_path,
                    "result", "equivalence", state, state))
            return PropagationResult(True, state, tuple(self.trace))
        except (BindingError, WindowDependency, _Reject) as error:
            # Numeric coercion proofs inspect both AST snapshots. A binding
            # failure in the mutated tree must use that tree's identity index.
            error_index = (self.index if id(error.node) in self.index.paths
                           else self.mutated_numeric_outputs.index)
            failed_group = error_index.group(error.node)
            self.trace.append(PropagationStep(
                failed_group.group_id, failed_group.kind, failed_group.root_path,
                error.role, "reject", incoming, None,
                tuple(self.requirements) or getattr(error, "requirements", ()), error.reason))
            return PropagationResult(False, None, tuple(self.trace), Rejection(
                error.reason, error_index.paths[id(error.node)],
                failed_group.group_id, error.role))

    def ascend(self, node, state, incoming=None, group=None, role="local"):
        group = group or self.index.group(node)
        incoming = state if incoming is None else incoming
        while True:
            parent = self.index.parent(node)
            if parent is not None and type(parent).__name__ == "CommonTableExpression":
                if node is group.root:
                    self.trace.append(PropagationStep(group.group_id, group.kind, group.root_path,
                        role, "compose_" + group.kind, incoming, state, tuple(self.requirements)))
                references = self.ctes.references.get(id(parent), [])
                if not references:
                    self.reject("unresolved_cte_reference", parent, "cte")
                outputs = []
                for source in references:
                    owner = self.index.group(parent)
                    self.trace.append(PropagationStep(owner.group_id, "cte", self.index.paths[id(parent)],
                        "definition", "bind_cte_reference", state, state, (Requirement(
                            "cte_reference", ".".join(map(str, self.index.paths[id(source)])), "proved"),)))
                    self.requirements = []
                    outputs.append(self.ascend(source, state, role="cte_reference"))
                if len(outputs) == 1:
                    return outputs[0]
                # Prove each reference's partial effect with the others fixed,
                # then compose all effects of this ONE definition mutation.
                set_sign = self.merge([o.set_direction for o in outputs], parent)
                columns = tuple(sorted({i for o in outputs for i in o.value_columns}))
                directions = [self.merge([o.direction_for(i) for o in outputs if i in o.value_columns], parent)
                              for i in columns]
                first = outputs[0]
                same_alignment = all((o.alignment, o.key_columns) ==
                                     (first.alignment, first.key_columns) for o in outputs)
                combined = replace(first, set_direction=set_sign, **_value_effects(columns, directions),
                    key_columns=first.key_columns if same_alignment else (),
                    alignment=first.alignment if same_alignment else "injective_rows",
                    excluded_columns=tuple(sorted({i for o in outputs for i in o.excluded_columns})))
                owner = self.index.group(parent)
                self.trace.append(PropagationStep(owner.group_id, "cte", self.index.paths[id(parent)],
                    "references", "compose_cte_references", state, combined))
                return combined
            if node is group.root:
                self.trace.append(PropagationStep(group.group_id, group.kind, group.root_path,
                    role, "compose_" + group.kind, incoming, state, tuple(self.requirements)))
                if parent is None:
                    if state.domain != "relation":
                        self.reject("root_is_not_relation", node)
                    return state
                group = self.index.group(parent)
                incoming, role = state, edge_role(parent, node)
                self.requirements = []
            state = self.transfer(parent, node, state)
            node = parent

    def transfer(self, parent, child, state):
        role = edge_role(parent, child)
        if state.is_unchanged:
            return self.equivalent_transfer(parent, child, state)
        if isinstance(parent, SelectNode):
            return self.query(parent, child, state)
        if self.in_excluded_projection(parent):
            # All wrappers in an excluded output are irrelevant to compared
            # values; do not require monotonicity for ABS/ROUND/CASE inside it.
            return _state(domain="scalar")
        if isinstance(parent, SetOperationNode):
            return self.set_operation(parent, child, state)
        if isinstance(parent, LogicalNode):
            return self.logical(parent, child, state)
        if isinstance(parent, ComparisonNode):
            return self.comparison(parent, child, state)
        if isinstance(parent, ArithmeticNode):
            return self.arithmetic(parent, child, state)
        if isinstance(parent, FunctionCallNode):
            return self.function(parent, child, state)
        if isinstance(parent, JoinNode):
            return self.join(parent, child, state)
        if isinstance(parent, FromNode):
            return self.from_input(parent, child, state)
        if isinstance(parent, SubqueryNode):
            return self.subquery(parent, child, state)
        if type(parent).__name__ == "Quantified":
            if state.has_value_changes:
                self.reject("unsupported_quantified_value", parent)
            return state
        if type(parent).__name__ == "SelectItem":
            return state
        if isinstance(parent, WithNode):
            self.guard_deterministic(parent)
            return replace(state, excluded_columns=self.excluded_outputs(parent))
        if isinstance(parent, ParenthesizedNode):
            return state
        self.reject("unsupported_node:" + type(parent).__name__, parent, role)
