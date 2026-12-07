"""Effective grouping keys without expanding or modifying the SQL AST."""

from ast_nodes.column_reference_node import ColumnReferenceNode
from ast_nodes.function_call_node import FunctionCallNode
from ast_nodes.select_node import SelectNode
from ast_nodes.set_operation_node import SetOperationNode
from ast_nodes.subquery_node import SubqueryNode
from ast_nodes.with_node import WithNode

from .output_lineage import is_window


def _local_members(expression):
    yield expression
    if isinstance(expression, (SelectNode, SetOperationNode, SubqueryNode, WithNode)):
        return
    for child in expression.iter_children():
        yield from _local_members(child)


def grouping_expressions(query):
    clause = query.group_by_clause
    if clause is None or not clause.all_columns:
        return query.group_by
    keys = []
    for item in query.projections:
        members = tuple(_local_members(item.expression))
        # DuckDB groups whole nonaggregate projection expressions. Constants
        # and independent scalar subqueries do not introduce a grouping key.
        if any(isinstance(node, FunctionCallNode)
               and (is_window(node) or node.function.func_type == "aggregate") for node in members):
            continue
        if any(isinstance(node, ColumnReferenceNode) or type(node).__name__ == "Star" for node in members):
            keys.append(item.expression)
    return keys


def is_grouped(query):
    if grouping_expressions(query):
        return True
    # GROUP BY ALL without aggregates still deduplicates input rows, including
    # an all-constant projection: empty input produces no output group.
    clause = query.group_by_clause
    expressions = [item.expression for item in query.projections]
    expressions += [expression for expression in (query.having, query.order_by_clause)
                    if expression is not None]
    return bool(clause is not None and clause.all_columns and not any(
        isinstance(node, FunctionCallNode) and not is_window(node)
        and node.function.func_type == "aggregate"
        for expression in expressions for node in _local_members(expression)
    ))
