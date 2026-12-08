"""Implements arithmetic expression AST nodes and related validation logic."""

#ArithmeticNode Class Definition - Arithmetic Expression Node
from typing import Set, Tuple, List
from .ast_node import ASTNode, render_node_for_diagnostics
from .column_reference_node import ColumnReferenceNode
from data_structures.node_type import NodeType

class ArithmeticNode(ASTNode):
    """Arithmetic Expression Node（Adding De-zero Protection）"""

    def __init__(self, operator: str, left=None, right=None):
        super().__init__(NodeType.ARITHMETIC)
        self.operator = operator
        self.metadata = {
            'operator': operator,
            'is_aggregate': False  #Arithmetic expression is not an aggregate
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
        """Collect column aliases referenced in arithmetic expressions"""
        aliases = set()
        for child in self.children:
            aliases.update(child.collect_column_aliases())
        return aliases

    def collect_table_aliases(self) -> Set[str]:
        """Collect table aliases referenced in arithmetic expressions"""
        aliases = set()
        for child in self.children:
            if hasattr(child, 'collect_table_aliases'):
                aliases.update(child.collect_table_aliases())
        return aliases

    def validate_columns(self, from_node: 'FromNode') -> Tuple[bool, List[str]]:
        """Verify that the column reference in the arithmetic expression is valid"""
        errors = []
        for child in self.children:
            if hasattr(child, 'validate_columns'):
                valid, child_errors = child.validate_columns(from_node)
                if not valid:
                    errors.extend(child_errors)
            elif isinstance(child, ColumnReferenceNode):
                if not child.is_valid(from_node):
                    errors.append(f"Invalid column reference: {render_node_for_diagnostics(child)}")
        return (len(errors) == 0, errors)

    def repair_columns(self, from_node: 'FromNode') -> None:
        """Fix invalid column references in arithmetic expressions"""
        for i, child in enumerate(self.children):
            if hasattr(child, 'repair_columns'):
                child.repair_columns(from_node)
            elif isinstance(child, ColumnReferenceNode) and not child.is_valid(from_node):
                replacement = child.find_replacement(from_node)
                if replacement:
                    self.children[i] = replacement
