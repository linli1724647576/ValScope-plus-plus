"""Small AST/state helpers shared by transfer rules."""
from __future__ import annotations
from ast_nodes.column_reference_node import ColumnReferenceNode
from ast_nodes.function_call_node import FunctionCallNode
from ast_nodes.literal_node import LiteralNode
from ast_nodes.parenthesized_node import ParenthesizedNode
from .models import PropagationState

class _Reject(Exception):
    def __init__(self, reason, node, role="local", requirements=()):
        self.reason, self.node, self.role = reason, node, role
        self.requirements = requirements


def _state(set_direction=None, value_direction=None, domain="relation", **kwargs):
    return PropagationState(set_direction, value_direction, domain, **kwargs)


def _value_effects(columns, directions):
    """Keep legacy uniform directions; encode mixed signs by output position."""
    pairs = tuple(zip(columns, directions))
    signs = {direction for _, direction in pairs}
    return dict(value_columns=tuple(columns),
                value_direction=next(iter(signs)) if len(signs) == 1 else None,
                column_directions=pairs if len(signs) > 1 else ())

def _same_expression(a, b):
    a, b = _unwrapped(a), _unwrapped(b)
    if type(a) is not type(b):
        return False
    if isinstance(a, ColumnReferenceNode):
        return (a.table_alias, a.column.name) == (b.table_alias, b.column.name)
    if isinstance(a, LiteralNode):
        return (str(a.value), a.data_type) == (str(b.value), b.data_type)
    if isinstance(a, FunctionCallNode):
        if (a.name.upper(), a.distinct) != (b.name.upper(), b.distinct):
            return False
    elif hasattr(a, "operator"):
        if a.operator != b.operator:
            return False
    else:
        return False
    left, right = list(a.iter_children()), list(b.iter_children())
    return len(left) == len(right) and all(_same_expression(x, y) for x, y in zip(left, right))

def _unwrapped(expression):
    while isinstance(expression, ParenthesizedNode):
        expression = expression.expression
    return expression
