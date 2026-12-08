"""SELECT projection operators."""
from ast_nodes.select_node import SelectNode
from contracts.mutation import Direction, MutationOperator, MutationType
from .common import _set_attr

def projection_operators():
    set_type, up = MutationType.SET, Direction.INCREASE
    return (
        MutationOperator("remove_distinct", set_type, up,
                                 lambda n: isinstance(n, SelectNode) and bool(n.distinct),
                                 _set_attr("distinct", False)),
    )
