"""Transfer rules for joins."""
from __future__ import annotations
from dataclasses import replace
from ast_nodes.column_reference_node import ColumnReferenceNode
from ast_nodes.function_call_node import FunctionCallNode
from ast_nodes.order_by_node import OrderByNode
from ast_nodes.select_node import SelectNode
from ast_nodes.set_operation_node import SetOperationNode
from ast_nodes.subquery_node import SubqueryNode
from ast_nodes.with_node import WithNode
from ..semantic.bindings import ScopeBindings
from ..semantic.groups import edge_role
from ..semantic.output_lineage import is_window
from ..models import Requirement
from ..proof.schema import SchemaProofContext
from ..utils import _unwrapped, _state
from ..context import AnalysisContext

class JoinRules(AnalysisContext):
    def fixed_single_lateral_row(self, source, state):
        """A scalar SELECT or direct local global aggregate supplies one row."""
        if state.set_direction is not None or not getattr(source, "metadata", {}).get("lateral"):
            return False
        query = source.query
        if self.fixed_scalar_row(query):
            return True
        if (not isinstance(query, SelectNode) or query.group_by_clause is not None
                or query.having is not None or not self.positive_limit_without_offset(query)
                or len(query.projections) != 1):
            return False
        expression = _unwrapped(query.projections[0].expression)
        if (not isinstance(expression, FunctionCallNode) or is_window(expression)
                or expression.function.func_type != "aggregate"):
            return False
        scope = ScopeBindings(query, self.ctes, self.index)
        references = []
        for argument in expression.arguments:
            for node in self.index.descendants(argument):
                if isinstance(node, (SelectNode, SubqueryNode, SetOperationNode, WithNode)):
                    return False
                if isinstance(node, FunctionCallNode) and (
                        is_window(node) or node.function.func_type == "aggregate"):
                    return False
                if isinstance(node, ColumnReferenceNode):
                    references.append(node)
        return (all(scope.resolve(n).scope == id(query) for n in references)
                if references else expression.name.upper() == "COUNT")

    def guard_join_chain(self, from_node, child):
        joins = from_node.joins
        start = joins.index(child) + 1 if child in joins else 0
        for join in joins[start:]:
            # The changed prefix is the preserved side of LEFT JOIN. Every
            # surviving input row keeps its exact match/NULL-extension bag.
            # RIGHT/FULL may replace an old NULL row when a match is added.
            if join.kind.upper().split()[0] not in {"INNER", "CROSS", "SEMI", "ANTI", "LEFT"}:
                self.reject("unsupported_outer_join_input", join, "left_relation")

    def derived_from(self, parent, child, state):
        if parent.joins or len(parent.parsed_relations) != 1:
            source = self.value_sources.get(id(parent), (child, state))[0]
            output = self.bind_join_values(parent, source, state)
            return replace(output, key_columns=(), alignment="injective_rows")
        # Only a single derived input with direct, unambiguous column lineage
        # is supported. Combined set/value effects remain together.
        relations = parent.parsed_relations
        if len(relations) != 1 or relations[0] is not child or parent.joins:
            self.reject("unsupported_derived_binding", parent)
        if ScopeBindings(self.index.parent(parent), self.ctes).source_query(child) is None:
            self.reject("unresolved_derived_binding", parent)
        return state

    def unchanged_join_expression(self, root, changed):
        """Check lexical columns and referenced CTEs, including correlations."""
        target = self.index.nodes[self.mutation.node_path]
        active = set()

        def visit(node):
            if node is target:
                return False
            if isinstance(node, WithNode):
                return visit(node.statement)
            if isinstance(node, ColumnReferenceNode):
                query = self.proof.query(node) if isinstance(self.proof, SchemaProofContext) else None
                if query is None:
                    query = self.index.parent(node)
                    while query is not None and not isinstance(query, SelectNode):
                        query = self.index.parent(query)
                return query is not None and ScopeBindings(query, self.ctes, self.index).resolve(node) not in changed
            if isinstance(node, OrderByNode):
                query = self.index.parent(node)
                for expression, _ in node.expressions:
                    reference = _unwrapped(expression)
                    if isinstance(reference, ColumnReferenceNode) and not reference.table_alias:
                        matches = [p.expression for p in query.projections if p.output_name == reference.column.name]
                        if len(matches) == 1:
                            if not visit(matches[0]):
                                return False
                            continue
                    if not visit(expression):
                        return False
                return True
            definition = self.ctes.definition(node)
            if definition is not None:
                if id(definition) in active:
                    return False
                active.add(id(definition))
                fixed = visit(definition.query)
                active.remove(id(definition))
                if not fixed:
                    return False
            return all(visit(child) for child in node.iter_children())
        return root is None or visit(root)

    def bind_join_values(self, from_node, source, state):
        query = self.index.parent(from_node)
        scope = ScopeBindings(query, self.ctes, self.index)
        if source not in scope.sources or scope.source_query(source) is None:
            self.reject("unsupported_derived_binding", from_node)
        changed = {scope.output(source, i): state.direction_for(i) for i in state.value_columns}
        row_direction = state.set_direction
        # Reject hidden dependency edges from another source (including CTE
        # re-use and LATERAL) before treating it as a fixed row bag.
        for sibling in scope.sources:
            if sibling is source:
                continue
            if getattr(sibling, "metadata", {}).get("lateral"):
                # Follow the left-to-right dependency graph. An earlier source
                # is fixed; a later one may consume changing output bindings.
                if scope.sources.index(sibling) < scope.sources.index(source):
                    self.prove_fixed_nested(sibling, changed, ignore_window_outputs=True)
                    continue
                lateral = self.lateral_parameters(sibling, changed)
                join = next((j for j in from_node.joins if j.relation is sibling), None)
                inner = (sibling in from_node.parsed_relations if join is None
                         else join.kind.upper().split()[0] in {"INNER", "CROSS"})
                fixed_left = (join is not None and join.kind.upper().split()[0] == "LEFT"
                              and self.fixed_single_lateral_row(sibling, lateral))
                if not lateral.is_unchanged and not inner and not fixed_left:
                    self.reject("unsupported_lateral_outer_dependency", sibling, "relation")
                row_direction = self.merge([row_direction, lateral.set_direction], sibling)
                for i in lateral.value_columns:
                    changed[scope.output(sibling, i)] = lateral.direction_for(i)
                continue
            if not self.unchanged_join_expression(sibling, changed):
                self.reject("unsupported_join_value_dependency", sibling, "relation")
        introduced = source in from_node.parsed_relations
        for join in from_node.joins:
            current = join.relation is source
            if current:
                introduced = True
            if not introduced:
                continue
            kind = join.kind.upper().split()[0]
            fixed_single = kind == "LEFT" and current and self.fixed_single_lateral_row(source, state)
            if kind not in {"INNER", "CROSS"} and not (kind == "LEFT" and not current) and not fixed_single:
                self.reject("unsupported_join_value_input", join, "right_relation" if current else "left_relation")
            # USING/NATURAL have implicit equality dependencies absent from ON.
            if join.natural or join.using_columns:
                self.reject("unsupported_join_value_dependency", join, "on")
            if not self.unchanged_join_expression(join.condition, changed):
                self.reject("unsupported_join_value_dependency", join, "on")
        self.value_sources[id(from_node)] = (source, state)
        self.join_changes[id(from_node)] = changed
        self.requirements.append(Requirement("fixed_join_matches", scope.table(source), "proved"))
        return replace(state, set_direction=row_direction)

    def lateral_parameters(self, source, changed):
        """A fixed local input bag, evaluated once per surviving left row."""
        if self.unchanged_join_expression(source, changed):
            self.prove_fixed_nested(source, changed, ignore_window_outputs=True)
            self.requirements.append(Requirement("fixed_lateral_parameters", "unchanged referenced columns", "proved"))
            return _state()
        query = source.query
        if not isinstance(query, SelectNode):
            self.reject("unsupported_lateral_parameter_query", source, "relation")
        self.prepare_query_windows(query, changed=changed)
        self.guard_query(query)
        scope = ScopeBindings(query, self.ctes, self.index)
        for item in query.projections:
            for node in self.scope_members(item.expression):
                if isinstance(node, FunctionCallNode) and node.function.func_type == "aggregate":
                    references = [n for arg in node.arguments for n in self.scope_members(arg)
                                  if isinstance(n, ColumnReferenceNode)]
                    if references and not any(scope.resolve(n).scope == id(query) for n in references):
                        self.reject("unsupported_lateral_outer_aggregate", node, "expression")
        # Nested FROM sources and ON conditions are not parameter-independent
        # just because the SELECT's own WHERE/projections can be composed.
        if query.from_clause is not None:
            self.prove_fixed_nested(query.from_clause, changed)
        output = self.query_value_changes(query, _state(), changed)
        if output.excluded_columns or self.projections.outputs(query):
            self.reject("unsupported_lateral_excluded_dependency", source, "relation")
        for i in self.windows.outputs(query):
            if any(isinstance(n, FunctionCallNode) and not is_window(n)
                   and n.function.func_type == "aggregate"
                   for n in self.scope_members(query.projections[i].expression)):
                self.reject("unsupported_lateral_excluded_aggregate", source, "relation")
        self.requirements.append(Requirement("lateral_parameter_direction", "bound outer columns", "proved"))
        return output

    def join(self, parent, child, state):
        role = edge_role(parent, child)
        kind = parent.kind.upper().split()[0]
        if state.has_value_changes and role == "right_relation" and (
                kind in {"INNER", "CROSS"} or kind == "LEFT" and self.fixed_single_lateral_row(child, state)):
            output = self.bind_join_values(self.index.parent(parent), child, state)
            return replace(output, key_columns=(), alignment="injective_rows")
        if kind in {"LEFT", "RIGHT", "FULL"}:
            # JOIN owns its right relation and ON only; changes in the
            # left prefix are checked by guard_join_chain below. A fixed
            # left input maps each RIGHT-preserved row to a fixed bag of
            # matching rows (or one NULL-extended row).
            if role == "on":
                self.reject("unsupported_outer_join_on", parent, role)
            if kind != "RIGHT" or role != "right_relation":
                self.reject("unsupported_outer_join_input", parent, role)
        elif kind not in {"INNER", "CROSS", "SEMI", "ANTI"}:
            self.reject("unsupported_join", parent, role)
        if state.has_value_changes:
            self.reject("unsupported_join_value_input", parent, role)
        if kind == "RIGHT" and state.domain != "relation":
            self.reject("unsupported_outer_join_input", parent, role)
        if role == "on" and state.domain != "predicate":
            self.reject("unsupported_join_predicate", parent, role)
        sign = state.set_direction
        if kind == "ANTI":
            sign = -sign if sign is not None else None
        return replace(state, set_direction=sign, domain="relation", alignment="identical_values")

    def from_input(self, parent, child, state):
        role = edge_role(parent, child)
        if state.has_value_changes:
            # Derived outputs need explicit reference binding below.
            return self.derived_from(parent, child, state)
        self.guard_join_chain(parent, child)
        return replace(state, domain="relation")
