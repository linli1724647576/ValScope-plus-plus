"""Explicit JOIN structure shared by parsed queries and RIFT."""
from .ast_node import ASTNode
from data_structures.node_type import NodeType

class JoinNode(ASTNode):
    def __init__(
        self,
        relation,
        kind="INNER",
        condition=None,
        alias="",
        using_columns=None,
        natural=False,
    ):
        super().__init__(NodeType.FROM)
        using_columns = list(using_columns or [])
        if condition is not None and using_columns:
            raise ValueError("JOIN cannot have both ON and USING clauses")
        if natural and (condition is not None or using_columns):
            raise ValueError("NATURAL JOIN cannot have an ON or USING clause")
        self.relation = relation
        self.kind = kind
        self.condition = condition
        self.alias = alias
        self.using_columns = using_columns
        self.natural = natural
        if isinstance(relation, ASTNode):
            self.add_child(relation)
        if condition is not None:
            self.add_child(condition)
        for column in using_columns:
            if isinstance(column, ASTNode):
                self.add_child(column)
