"""Explicit parenthesized SQL expression."""
from .ast_node import ASTNode
from data_structures.node_type import NodeType

class ParenthesizedNode(ASTNode):
    def __init__(self, expression):
        super().__init__(NodeType.ARITHMETIC)
        self.expression = expression
        self.add_child(expression)
