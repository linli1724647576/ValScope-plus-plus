"""Join structure and ON predicate operators."""
from ast_nodes.join_node import JoinNode
from .predicates import _clause
from contracts.mutation import Direction, MutationOperator, MutationType
from .common import _set_attr, _true

def _join_kind(node):
    return node.kind.upper().split()[0] if isinstance(node, JoinNode) else ""

def join_operators():
    set_type, up = MutationType.SET, Direction.INCREASE
    return (
        MutationOperator("replace_join_on_with_true", set_type, up,
                                 lambda n: _clause(n, JoinNode, "condition")
                                 and _join_kind(n.parent) in {"INNER", "SEMI"}, _true),
        MutationOperator("replace_anti_join_on_with_true", set_type, up,
                                 lambda n: _clause(n, JoinNode, "condition")
                                 and _join_kind(n.parent) == "ANTI", _true),
        MutationOperator("inner_join_to_left", set_type, up,
                                 lambda n: _join_kind(n) == "INNER" and n.condition is not None,
                                 _set_attr("kind", "LEFT")),
    )
