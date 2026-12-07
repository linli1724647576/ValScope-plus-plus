"""A table-valued function with structural arguments and output columns."""

from .ast_node import ASTNode
from data_structures.node_type import NodeType


class TableFunctionNode(ASTNode):
    def __init__(self, function, alias=None, column_names=None, columns=None, lateral=False):
        super().__init__(NodeType.FROM)
        self.function = function
        self.alias = alias
        self.column_names = list(column_names or [])
        self.columns = list(columns or [])
        self.lateral = lateral
        self.add_child(function)

    def has_column(self, name):
        return any(column.name == name for column in self.columns)
