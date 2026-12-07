"""Implements WITH/CTE AST nodes and CTE registry operations."""

#WithNode class definition - with clause node (CTE)
from typing import List
from .ast_node import ASTNode
from data_structures.node_type import NodeType

class WithNode(ASTNode):
    """WITHClause Node（CTE）"""
    
    def __init__(self, ctes=None, statement=None, recursive=False):
        super().__init__(NodeType.WITH)
        self.ctes = []  #Each element in the list is (cte_name, select_node, num_columns)
        self.parsed_ctes = list(ctes or [])
        self.statement = statement
        self.recursive = recursive
        for cte in self.parsed_ctes:
            self.add_child(cte)
        if statement is not None:
            self.add_child(statement)
        
    def add_cte(self, name, select_node, num_columns=3):
        self.ctes.append((name, select_node, num_columns))
        self.add_child(select_node)
        
    def get_cte_columns(self, cte_name):
        """Get the number of columns for the specified CTE"""
        for name, _, num_columns in self.ctes:
            if name == cte_name:
                return num_columns
        return 3  #Returns 3 columns by default
