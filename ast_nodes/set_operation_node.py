"""Implements UNION/INTERSECT/EXCEPT AST nodes and combined query handling."""

#SetOperationNode Class Definition - Collection Operations Node
from typing import List, Set, Tuple
from .ast_node import ASTNode
from data_structures.node_type import NodeType

class SetOperationNode(ASTNode):
    """Collections Operations Node（UNION/UNION ALL/INTERSECT/EXCEPT）"""

    def __init__(self, operation_type: str, left=None, right=None):
        super().__init__(NodeType.SET_OPERATION)
        self.operation_type = operation_type  # 'UNION', 'UNION ALL', 'INTERSECT', 'EXCEPT'
        self.queries: List['SelectNode'] = []  #Participate in select queries for collection operations
        self.operations: List[str] = []  #Operator before each query after the first one
        self.parsed_mode = left is not None or right is not None
        if left is not None:
            self.add_query(left)
        if right is not None:
            self.add_query(right, operation_type)

    @property
    def left(self):
        return self.queries[0] if self.queries else None

    @property
    def right(self):
        return self.queries[1] if len(self.queries) > 1 else None

    @property
    def operator(self):
        return self.operations[0] if self.operations else self.operation_type

    def add_query(self, select_node: 'SelectNode', operation_type: str = None) -> None:
        """Add a select query that participates in a collection operation"""
        if self.queries:
            self.operations.append((operation_type or self.operation_type).upper())
        self.queries.append(select_node)
        self.add_child(select_node)

    def _render_operation(self, operation: str, force_union_all: bool) -> str:
        operation = (operation or self.operation_type).upper()
        if force_union_all and operation in {"EXCEPT", "INTERSECT"}:
            return "UNION ALL"
        return operation

    def contains_window_function(self) -> bool:
        """Check to include window functions"""
        for query in self.queries:
            if query.contains_window_function():
                return True
        return False

    def contains_aggregate_function(self) -> bool:
        """Check for the inclusion of aggregate functions"""
        for query in self.queries:
            if query.contains_aggregate_function():
                return True
        return False

    def get_referenced_columns(self) -> Set[str]:
        """Get all referenced columns"""
        columns = set()
        for query in self.queries:
            columns.update(query.get_referenced_columns())
        return columns

    def get_defined_aliases(self) -> Set[str]:
        aliases = set()
        for query in self.queries:
            if hasattr(query, "get_defined_aliases"):
                aliases.update(query.get_defined_aliases())
        return aliases

    def validate_all_columns(self) -> Tuple[bool, List[str]]:
        errors = []
        for query in self.queries:
            if not hasattr(query, "validate_all_columns"):
                continue
            valid, query_errors = query.validate_all_columns()
            if not valid:
                errors.extend(query_errors)
        return not errors, errors

    def repair_invalid_columns(self) -> None:
        for query in self.queries:
            if hasattr(query, "repair_invalid_columns"):
                query.repair_invalid_columns()
