"""Syntax-level table reference used before schema metadata binding."""
from .ast_node import ASTNode
from data_structures.node_type import NodeType

class TableReferenceNode(ASTNode):
    def __init__(self, name, alias=None):
        super().__init__(NodeType.FROM)
        self.name = name
        self.alias = alias
