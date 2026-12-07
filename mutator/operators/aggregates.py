"""Aggregate value replacements and DISTINCT toggles."""
from copy import copy
from ast_nodes.function_call_node import FunctionCallNode
from contracts.mutation import Direction, MutationOperator, MutationType
from .common import _set_attr

def _aggregate(node, name):
    return (isinstance(node, FunctionCallNode) and node.name.upper() == name
            and node.function.func_type == "aggregate" and bool(node.arguments))

def _rename(name):
    def apply(node):
        # Generated ASTs can share a Function descriptor across call nodes.
        node.function = copy(node.function)
        node.function.name = name
        node.metadata["function_name"] = name
        node.metadata["return_type"] = "unknown"
        node.function.return_type = "unknown"
    return apply

def _has_star(node):
    return any(type(arg).__name__ == "Star" for arg in node.arguments)

def aggregate_operators():
    value_type = MutationType.VALUE
    up, down, conditional = Direction.INCREASE, Direction.DECREASE, Direction.CONDITIONAL
    operators = []
    for source, target, direction in (("AVG", "MAX", up), ("MIN", "MAX", up), ("MAX", "MIN", down)):
        operators.append(MutationOperator(
            f"{source.lower()}_to_{target.lower()}", value_type, direction,
            lambda n, s=source: _aggregate(n, s), _rename(target),
            "Ordered numeric arguments; same input multiset and NULL policy."))
    for distinct in (False, True):
        operators.append(MutationOperator(
            "count_distinct_to_count" if distinct else "count_to_count_distinct",
            value_type, up if distinct else down,
            lambda n, d=distinct: _aggregate(n, "COUNT") and n.distinct == d and not _has_star(n),
            _set_attr("distinct", not distinct)))
        operators.append(MutationOperator(
            "sum_distinct_to_sum" if distinct else "sum_to_sum_distinct",
            value_type, conditional,
            lambda n, d=distinct: _aggregate(n, "SUM") and n.distinct == d and not _has_star(n),
            _set_attr("distinct", not distinct),
            ("Nonnegative inputs: increase; nonpositive inputs: decrease; mixed signs: unknown."
             if distinct else
             "Nonnegative inputs: decrease; nonpositive inputs: increase; mixed signs: unknown.")))
    return tuple(operators)
