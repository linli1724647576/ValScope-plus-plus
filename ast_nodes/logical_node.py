"""Implements logical (AND/OR/NOT) AST nodes and composition utilities."""

#LogicalNode Class Definition - Logical Expression Node
from typing import Set, Tuple, List
from .ast_node import ASTNode
from data_structures.node_type import NodeType

class LogicalNode(ASTNode):
    """Logical Expression Node"""

    def __init__(self, operator: str, left=None, right=None):
        super().__init__(NodeType.LOGICAL)
        self.operator = operator
        self.metadata = {
            'operator': operator,
            'is_aggregate': False  #Logical expressions are not aggregates
        }
        if left is not None:
            self.add_child(left)
        if right is not None:
            self.add_child(right)

    @property
    def left(self):
        return self.children[0] if self.children else None

    @property
    def right(self):
        return self.children[1] if len(self.children) > 1 else None

    def collect_column_aliases(self) -> Set[str]:
        """Collect column aliases referenced in logical expressions"""
        aliases = set()
        for child in self.children:
            aliases.update(child.collect_column_aliases())
        return aliases

    def collect_table_aliases(self) -> Set[str]:
        """Collect table aliases referenced in logical expressions"""
        aliases = set()
        for child in self.children:
            if hasattr(child, 'collect_table_aliases'):
                aliases.update(child.collect_table_aliases())
        return aliases

    def validate_columns(self, from_node: 'FromNode') -> Tuple[bool, List[str]]:
        """Verify that the column reference in the logical expression is valid"""
        errors = []
        for child in self.children:
            if hasattr(child, 'validate_columns'):
                valid, child_errors = child.validate_columns(from_node)
                if not valid:
                    errors.extend(child_errors)
        return (len(errors) == 0, errors)

    def repair_columns(self, from_node: 'FromNode') -> None:
        """Fix invalid column references in logical expressions"""
        for child in self.children:
            if hasattr(child, 'repair_columns'):
                child.repair_columns(from_node)
