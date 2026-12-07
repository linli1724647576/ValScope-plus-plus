"""Implements ORDER BY AST nodes and sort expression formatting."""

#OrderByNode class definition - order BY clause node
from typing import List, Tuple
from .ast_node import ASTNode
from data_structures.node_type import NodeType

class OrderByNode(ASTNode):
    """ORDER BYClause Node"""

    def __init__(
        self,
        all_columns: bool = False,
        all_direction: str = None,
        all_nulls: str = None,
    ):
        super().__init__(NodeType.ORDER_BY)
        self.expressions: List[Tuple[ASTNode, str]] = []  # (expression, direction)
        self.all_columns = all_columns
        self.all_direction = all_direction
        self.all_nulls = all_nulls

    def add_expression(self, expr: ASTNode, direction: str = 'ASC') -> None:
        self.expressions.append((expr, direction))
        self.add_child(expr)

    def collect_table_aliases(self) -> set:
        aliases = set()
        for expr, _ in self.expressions:
            aliases.update(expr.collect_table_aliases())
        return aliases
