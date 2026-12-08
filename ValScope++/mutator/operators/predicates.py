"""Predicate relaxation operators."""
from decimal import Decimal, InvalidOperation, localcontext
import re
from ast_nodes.arithmetic_node import ArithmeticNode
from ast_nodes.comparison_node import ComparisonNode
from ast_nodes.literal_node import LiteralNode
from ast_nodes.logical_node import LogicalNode
from ast_nodes.select_node import SelectNode
from contracts.mutation import Direction, MutationOperator, MutationType
from .common import _true

def _number(node):
    if isinstance(node, LiteralNode):
        if str(node.data_type).lower() not in {
            "number", "int", "integer", "bigint", "smallint", "float",
            "double", "decimal", "numeric", "real",
        } or isinstance(node.value, bool):
            return None
        try:
            value = Decimal(str(node.value))
            return value if value.is_finite() else None
        except InvalidOperation:
            return None
    if (isinstance(node, ArithmeticNode) and node.operator in {"+", "-"}
            and len(node.children) == 1):
        value = _number(node.children[0])
        if value is not None:
            return value.copy_negate() if node.operator == "-" else value
    return None

def _is_true(node):
    return (isinstance(node, ComparisonNode) and node.operator == "="
            and len(node.children) == 2
            and all(isinstance(child, LiteralNode) for child in node.children)
            and _number(node.left) == _number(node.right) == Decimal(1))

def _clause(node, owner_type, attr):
    owner = node.parent
    return (isinstance(owner, owner_type) and getattr(owner, attr) is node
            and not _is_true(node))

def _relax_threshold(node):
    value = _number(node.right)
    # Preserve exact decimal order, including zero and negative fractions.
    with localcontext() as context:
        context.prec = max(28, len(value.as_tuple().digits) + abs(value.adjusted()) + 2)
        value += -1 if node.operator in {">", ">="} else 1
    node.replace_child(node.right, LiteralNode(format(value, "f"), "number"))

def _pattern(node):
    if (not isinstance(node, ComparisonNode) or len(node.children) != 2
            or not isinstance(node.right, LiteralNode)
            or not isinstance(node.right.value, str)):
        return None
    pattern = node.right.value
    # Backslash/ESCAPE and regex syntax need dialect-specific analysis.
    # Restrict to an unescaped LIKE language and literal-only regexes.
    if "\\" in pattern:
        return None
    if node.operator.upper() in {"LIKE", "ILIKE", "NOT LIKE", "NOT ILIKE"}:
        return re.sub(r"[a-zA-Z0-9]", "%", pattern)
    if node.operator.upper() in {
        "REGEXP", "RLIKE", "IREGEXP", "NOT REGEXP", "NOT RLIKE", "NOT IREGEXP",
    } and re.fullmatch(r"[a-zA-Z0-9]+", pattern):
        return ".*"
    return None

def _relax_pattern(node):
    node.replace_child(node.right, LiteralNode(_pattern(node), node.right.data_type))

def predicate_operators():
    set_type, up, down = MutationType.SET, Direction.INCREASE, Direction.DECREASE
    return (
        MutationOperator("replace_where_with_true", set_type, up,
                                 lambda n: _clause(n, SelectNode, "where"), _true),
        MutationOperator("replace_having_with_true", set_type, up,
                                 lambda n: _clause(n, SelectNode, "having"), _true),
        MutationOperator("drop_and_operand", set_type, up,
                                 lambda n: isinstance(n, LogicalNode) and n.operator.upper() == "AND"
                                 and len(n.children) == 2, lambda n: n.left.copy()),
        MutationOperator("relax_comparison", set_type, up,
                                 lambda n: isinstance(n, ComparisonNode)
                                 and n.operator in {">", ">=", "<", "<="}
                                 and len(n.children) == 2 and _number(n.right) is not None,
                                 _relax_threshold),
        MutationOperator("relax_pattern", set_type, up,
                                 lambda n: _pattern(n) is not None and _pattern(n) != n.right.value
                                 and not n.operator.upper().startswith("NOT "), _relax_pattern),
        MutationOperator("relax_negated_pattern", set_type, down,
                                 lambda n: _pattern(n) is not None and _pattern(n) != n.right.value
                                 and n.operator.upper().startswith("NOT "), _relax_pattern),
    )
