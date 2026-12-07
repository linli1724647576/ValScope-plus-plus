"""Binary set-operation replacements."""
from ast_nodes.set_operation_node import SetOperationNode
from contracts.mutation import Direction, MutationOperator, MutationType

def _set_operation(node, target):
    # The parser represents one binary edge in both fields. Update them as
    # one logical edit; never emit a mutant for each representation.
    node.operation_type = target
    node.operations[0] = target

def _setop_is(node, operator):
    return (isinstance(node, SetOperationNode) and len(node.queries) == 2
            and len(node.operations) == 1 and node.operator.upper() == operator)

def set_operation_operators():
    set_type, up, down = MutationType.SET, Direction.INCREASE, Direction.DECREASE
    operators = []
    for source, target, name, direction in (
        ("UNION", "UNION ALL", "union_to_union_all", up),
        ("UNION ALL", "UNION", "union_all_to_union", down),
        ("INTERSECT", "UNION", "intersect_to_union", up),
        ("INTERSECT ALL", "UNION ALL", "intersect_all_to_union_all", up),
        ("EXCEPT", "UNION ALL", "except_to_union_all", up),
        ("EXCEPT ALL", "UNION ALL", "except_all_to_union_all", up),
    ):
        operators.append(MutationOperator(
            name, set_type, direction, lambda n, s=source: _setop_is(n, s),
            lambda n, t=target: _set_operation(n, t)))
    return tuple(operators)
