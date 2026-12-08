"""CREATE TABLE AS query statement node used by materialization."""
from .ast_node import ASTNode
from data_structures.node_type import NodeType


class CreateTableNode(ASTNode):
    def __init__(self, table_name: str, query: ASTNode, temporary: bool = False,
                 if_not_exists: bool = False, ignore_conversion_errors: bool = False):
        super().__init__(NodeType.CREATE_TABLE)
        if not table_name:
            raise ValueError("CREATE TABLE requires a table name")
        if query is None:
            raise ValueError("CREATE TABLE AS requires a query")
        self.table_name = table_name
        self.query = query
        self.temporary = temporary
        self.if_not_exists = if_not_exists
        self.ignore_conversion_errors = ignore_conversion_errors
        self.add_child(query)
        self.metadata.update({
            "temporary": temporary,
            "if_not_exists": if_not_exists,
            "ignore_conversion_errors": ignore_conversion_errors,
        })
