"""Transfer rules for query."""
from __future__ import annotations
from ..semantic.grouping import grouping_expressions, is_grouped
from dataclasses import replace
from ast_nodes.arithmetic_node import ArithmeticNode
from ast_nodes.column_reference_node import ColumnReferenceNode
from ast_nodes.comparison_node import ComparisonNode
from ast_nodes.function_call_node import FunctionCallNode
from ast_nodes.literal_node import LiteralNode
from ast_nodes.logical_node import LogicalNode
from ast_nodes.select_node import SelectNode
from ast_nodes.set_operation_node import SetOperationNode
from ast_nodes.subquery_node import SubqueryNode
from ast_nodes.with_node import WithNode
from ..semantic.bindings import BindingError, ScopeBindings
from ..semantic.groups import edge_role
from ..utils import _state, _same_expression, _unwrapped, _value_effects
from ..context import AnalysisContext

class QueryRules(AnalysisContext):
    def query(self, query, child, state):
        self.prepare_query_windows(query, child, state)
        self.guard_query(query)
        output = self.query_transfer(query, child, state)
        return replace(output, excluded_columns=self.excluded_outputs(query))

    def query_transfer(self, query, child, state):
        role = edge_role(query, child)
        if role in {"limit", "offset", "order_by", "group_by"}:
            self.reject("unsupported_changed_" + role, query, role)
        if role == "projection":
            return self.projection_value(query, child, state)
        if role == "having":
            if state.domain != "predicate":
                self.reject("unsupported_having_input", query, role)
            return _state(state.set_direction, alignment="identical_values")
        if role == "where":
            if state.domain != "predicate":
                self.reject("unsupported_where_input", query, role)
            return self.input_rows(query, state.set_direction)
        if role == "from":
            if state.has_value_changes:
                return self.derived_query(query, state)
            return self.input_rows(query, state.set_direction)
        self.reject("unsupported_query_port", query, role)

    def projection_value(self, query, item, state):
        column = next(i for i, p in enumerate(query.projections) if p is item)
        if column in self.windows.outputs(query):
            keys = self.group_keys(query) if is_grouped(query) else ()
            return _state(key_columns=keys, alignment="group_keys" if keys else "unchanged_rows")
        if state.domain == "predicate":
            # A predicate edit in SELECT changes this output, not input rows.
            # Exclude its whole value and compare every remaining position
            # exactly, preserving NULLs and duplicate row multiplicities.
            self.projections.exclude(query, column)
            self.projections.guard(query)
            return _state(alignment="identical_values")
        if state.domain != "scalar":
            self.reject("unsupported_projection_input", query, "projection")
        if query.distinct:
            self.reject("unsupported_value_distinct", query, "projection")
        # SQL aliases / ordinals can feed sibling clauses, not just ancestors.
        alias = item.output_name
        for expression in grouping_expressions(query):
            expression = _unwrapped(expression)
            if isinstance(expression, LiteralNode) and expression.value == str(column + 1):
                self.reject("unsupported_projection_reference", query, "group_by")
        for clause in (query.group_by_clause, query.having):
            if clause is None:
                continue
            for node in self.scope_members(clause):
                if isinstance(node, ColumnReferenceNode) and not node.table_alias and node.column.name == alias:
                    self.reject("unsupported_projection_reference", query, "projection")
        keys = self.group_keys(query) if is_grouped(query) else ()
        if column in keys or any(_same_expression(item.expression, key) for key in grouping_expressions(query)):
            self.reject("unsupported_changed_group_key", query, "projection")
        return _state(value_direction=state.value_direction,
                      value_columns=(column,) if state.has_value_changes else (),
                      key_columns=keys, alignment="group_keys" if keys else "unchanged_rows")

    def group_keys(self, query):
        keys = []
        for expression in grouping_expressions(query):
            matches = [i for i, p in enumerate(query.projections)
                       if _same_expression(expression, p.expression)]
            if not matches:
                # A hidden/wrapped key prevents exact group identification,
                # but does not invalidate the monotone row/value contract.
                return ()
            keys.append(matches[0])
        return tuple(dict.fromkeys(keys))

    def derived_query(self, query, state):
        joined = id(query.from_clause) in self.value_sources
        source = (self.value_sources[id(query.from_clause)][0] if joined
                  else query.from_clause.parsed_relations[0])
        scope = ScopeBindings(query, self.ctes, self.index)
        inner = scope.source_query(source)
        if inner is None:
            self.reject("unsupported_derived_binding", query, "from")
        changed = self.join_changes.get(id(query.from_clause))
        if changed is None:
            changed = {scope.output(source, i): state.direction_for(i) for i in state.value_columns}
        return self.query_value_changes(query, state, changed, source, joined)

    def query_value_changes(self, query, state, changed, source=None, joined=True):
        """Compose named value dependencies, including outer LATERAL parameters."""
        scope = ScopeBindings(query, self.ctes, self.index)
        if query.distinct:
            self.reject("unsupported_derived_binding", query, "from")
        excluded = self.excluded_outputs(query)
        aggregated = is_grouped(query) or any(isinstance(n, FunctionCallNode) and n.function.func_type == "aggregate"
               for i, p in enumerate(query.projections) if i not in excluded
               for n in self.scope_members(p.expression)) or (
                   query.having is not None and any(isinstance(n, FunctionCallNode)
                   and n.function.func_type == "aggregate" for n in self.scope_members(query.having)))
        if query.having is not None and not aggregated:
            self.reject("unsupported_derived_binding", query, "having")
        def delta(expression):
            # Recurse only in this scope. Nested SELECTs have their own table
            # bindings; a reused alias there must never match this source.
            if isinstance(expression, (SubqueryNode, SelectNode, SetOperationNode, WithNode)):
                self.prove_fixed_nested(expression, changed)
                return None
            if isinstance(expression, ColumnReferenceNode):
                if (not expression.table_alias and scope.outer_scope() is not None
                        and any(scope.output_names(s) is None for s in scope.sources)):
                    self.reject("unproved_unqualified_column_ownership", expression, "expression")
                if scope.resolve(expression) in changed:
                    return _state(value_direction=changed[scope.resolve(expression)], domain="scalar")
                return None
            inputs = [(child, delta(child)) for child in expression.iter_children()]
            inputs = [(child, value) for child, value in inputs if value is not None]
            if not inputs:
                return None
            if isinstance(expression, FunctionCallNode) and expression.function.func_type == "aggregate":
                # With a fixed input bag, SUM/MIN/MAX/AVG preserve argument
                # order, COUNT preserves cardinality if NULLness is fixed.
                # Added/removed rows require an independent aggregate rule.
                if state.set_direction is not None:
                    self.reject("unsupported_derived_aggregate", expression)
            # A sibling is fixed only if its entire subtree is unchanged.
            # +, -, inequalities and logical connectives compose partial
            # monotonicities; multiplication/division with two changed inputs
            # need a separate joint rule, so they are not combined blindly.
            if len(inputs) > 1 and not (
                isinstance(expression, ArithmeticNode) and expression.operator in {"+", "-"}
                or isinstance(expression, ComparisonNode) and expression.operator in {">", ">=", "<", "<="}
                or isinstance(expression, LogicalNode) and expression.operator.upper() in {"AND", "OR"}
            ):
                self.reject("unsupported_joint_expression", expression)
            outputs = [self.transfer(expression, child, value) for child, value in inputs]
            combined = replace(outputs[0],
                           set_direction=self.merge([o.set_direction for o in outputs], expression),
                           value_direction=self.merge([o.value_direction for o in outputs], expression))
            return None if combined.is_unchanged else combined

        filtered = delta(query.where) if query.where is not None else None
        row_direction = self.merge([state.set_direction,
                                   filtered.set_direction if filtered else None], query)
        if filtered is not None and filtered.domain != "predicate":
            self.reject("unsupported_derived_filter", query, "where")
        if aggregated:
            if row_direction is not None:
                # A correlated predicate may grow/shrink this query's fixed
                # input bag. Reuse aggregate set rules only if projected
                # arguments/group keys do not also depend on changing values.
                if state.set_direction is None and all(delta(p.expression) is None
                        for p in query.projections if p.expression is not None) and all(
                        delta(key) is None for key in grouping_expressions(query)) and query.having is None:
                    return self.input_rows(query, row_direction)
                self.reject("unsupported_derived_aggregate", query, "from")
            for expression in grouping_expressions(query):
                if isinstance(_unwrapped(expression), LiteralNode):
                    self.reject("unsupported_projection_reference", query, "group_by")
                if delta(expression) is not None:
                    self.reject("unsupported_changed_group_key", query, "group_by")
            # Projection aliases in HAVING/GROUP BY need sibling dependency
            # composition; refuse rather than mistaking them for fixed input.
            for clause in (query.group_by_clause, query.having):
                if clause is not None and any(isinstance(n, ColumnReferenceNode) and not n.table_alias
                        and any(p.output_name == n.column.name for p in query.projections)
                        for n in self.scope_members(clause)):
                    self.reject("unsupported_projection_reference", query)
            columns, deltas = [], []
            for i, item in enumerate(query.projections):
                if i in excluded:
                    continue
                current = delta(item.expression)
                if current is not None:
                    if current.domain == "predicate":
                        self.projections.exclude(query, i)
                    elif current.value_direction is not None:
                        columns.append(i)
                        deltas.append(current.value_direction)
            self.projections.guard(query)
            having = delta(query.having) if query.having is not None else None
            if having is not None and having.domain != "predicate":
                self.reject("unsupported_having_expression", query.having)
            keys = self.group_keys(query) if is_grouped(query) else ()
            return _state(having.set_direction if having else None,
                          **_value_effects(columns, deltas), key_columns=keys,
                          alignment=("group_keys" if keys else "injective_rows" if is_grouped(query)
                                     else "single_group" if query.having is not None else "single_row"))
        columns, deltas = [], []
        for i, item in enumerate(query.projections):
            if i in excluded:
                continue
            current = delta(item.expression)
            if current is not None:
                if current.domain != "scalar":
                    self.reject("unsupported_derived_expression", query, "projection")
                if current.value_direction is not None:
                    columns.append(i)
                    deltas.append(current.value_direction)
            elif type(item.expression).__name__ == "Star":
                self.reject("unresolved_derived_star", query, "projection")
        keys = []
        for key in (() if joined else state.key_columns):
            try:
                binding = scope.output(source, key)
            except BindingError:
                keys = []
                break
            matches = [i for i, p in enumerate(query.projections)
                       if isinstance(p.expression, ColumnReferenceNode) and scope.matches(p.expression, binding)]
            if not matches:
                keys = []
                break
            keys.append(matches[0])
        alignment = "injective_rows" if joined else state.alignment
        if alignment == "group_keys" and not keys:
            alignment = "injective_rows"
        if alignment == "unchanged_rows" and row_direction is not None:
            # A changed value can admit/remove rows through the outer filter.
            # Its contract needs an injection on the surviving side, even
            # when the child's original set was fixed.
            alignment = "injective_rows"
        if query.where is not None and alignment == "single_row":
            alignment = "single_group"
        return replace(state, set_direction=row_direction, **_value_effects(columns, deltas),
                       key_columns=tuple(keys), alignment=alignment)
