"""Transfer rules for aggregation."""
from __future__ import annotations
from ..semantic.grouping import grouping_expressions, is_grouped
from ast_nodes.column_reference_node import ColumnReferenceNode
from ast_nodes.comparison_node import ComparisonNode
from ast_nodes.function_call_node import FunctionCallNode
from ast_nodes.literal_node import LiteralNode
from ast_nodes.logical_node import LogicalNode
from ..utils import _state, _same_expression, _unwrapped, _value_effects
from ..context import AnalysisContext

class AggregationRules(AnalysisContext):
    def aggregate_delta(self, expression, direction, query):
        expression = _unwrapped(expression)
        if self.fixed_group_expression(expression, query):
            return None
        if isinstance(expression, LiteralNode):
            return None
        if isinstance(expression, ColumnReferenceNode):
            if any(_same_expression(expression, key) for key in grouping_expressions(query)):
                return None
            # HAVING can reference an aggregate output alias.
            matches = [p.expression for p in query.projections if p.output_name == expression.column.name]
            if len(matches) == 1 and isinstance(_unwrapped(matches[0]), FunctionCallNode):
                return self.aggregate_delta(matches[0], direction, query)
            self.reject("unresolved_aggregate_reference", expression)
        if isinstance(expression, FunctionCallNode):
            name = expression.name.upper()
            if expression.function.func_type != "aggregate":
                self.reject("unsupported_aggregate_expression", expression)
            if name == "COUNT":
                return direction
            if name in {"MIN", "MAX", "SUM"} and is_grouped(query):
                arg = expression.arguments[0]
                self.require(arg, "nonnull", "aggregate argument", expression)
                if name == "SUM":
                    self.require(arg, "nonnegative", "SUM argument", expression)
                return -direction if name == "MIN" and direction is not None else direction
            self.reject("unsupported_set_aggregate:" + name, expression)
        self.reject("unsupported_aggregate_expression", expression)

    def having_delta(self, expression, direction, query):
        expression = _unwrapped(expression)
        if isinstance(expression, LogicalNode):
            deltas = [self.having_delta(c, direction, query) for c in expression.children]
            if expression.operator.upper() == "NOT":
                return -deltas[0] if deltas[0] is not None else None
            if expression.operator.upper() not in {"AND", "OR"}:
                self.reject("unsupported_having_expression", expression)
            return self.merge(deltas, expression)
        if isinstance(expression, ComparisonNode) and expression.operator in {">", ">=", "<", "<="}:
            left = self.aggregate_delta(expression.left, direction, query)
            right = self.aggregate_delta(expression.right, direction, query)
            factor = 1 if expression.operator in {">", ">="} else -1
            return self.merge([left * factor if left is not None else None,
                               -right * factor if right is not None else None], expression)
        # Unchanged group-key predicates do not affect the direction.
        if not any(isinstance(n, FunctionCallNode) or isinstance(n, ColumnReferenceNode)
                   and not any(_same_expression(n, key) for key in grouping_expressions(query))
                   for n in self.scope_members(expression)):
            return None
        self.reject("unsupported_having_expression", expression)

    def input_rows(self, query, direction):
        aggregates = [n for p in query.projections for n in self.scope_members(p.expression)
                      if isinstance(n, FunctionCallNode) and n.function.func_type == "aggregate"]
        if query.having is not None:
            aggregates += [n for n in self.scope_members(query.having) if isinstance(n, FunctionCallNode)
                           and n.function.func_type == "aggregate"]
        if not aggregates and not is_grouped(query):
            if query.having is not None:
                self.reject("unsupported_nongroup_having", query, "having")
            return _state(direction, alignment="identical_values")
        # Input-row edits may change projected aggregate predicates. Apply
        # the same output omission as a predicate edited directly in SELECT.
        # This must precede delta proofs and the DISTINCT/alias guards.
        for i, item in enumerate(query.projections):
            if isinstance(_unwrapped(item.expression), (ComparisonNode, LogicalNode)):
                self.projections.exclude(query, i)
        self.projections.guard(query)
        keys = self.group_keys(query) if is_grouped(query) else ()
        row_direction = direction if is_grouped(query) else None
        excluded = self.excluded_outputs(query)
        if set(keys) & set(excluded):
            keys = ()
        deltas = [None if i in excluded else self.aggregate_delta(p.expression, direction, query)
                  for i, p in enumerate(query.projections)]
        columns = tuple(i for i, d in enumerate(deltas) if d is not None)
        if query.distinct and columns:
            self.reject("unsupported_value_distinct", query)
        if query.having is not None:
            having = self.having_delta(query.having, direction, query)
            row_direction = self.merge([row_direction, having], query)
        return _state(row_direction, **_value_effects(columns, [deltas[i] for i in columns]),
                      key_columns=keys, alignment=("group_keys" if keys else
                          "injective_rows" if is_grouped(query) else
                          "single_group" if query.having is not None else "single_row"))
