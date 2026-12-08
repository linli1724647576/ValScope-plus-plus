"""Row-value query used by standalone and derived ``VALUES`` clauses."""

from .ast_node import ASTNode
from data_structures.node_type import NodeType


class ValuesNode(ASTNode):
    """A rectangular sequence of SQL expression rows."""

    def __init__(self, rows):
        super().__init__(NodeType.VALUES)
        rows = [list(row) for row in rows]
        if not rows or not rows[0]:
            raise ValueError("VALUES requires at least one non-empty row")
        width = len(rows[0])
        if any(len(row) != width for row in rows):
            raise ValueError("VALUES rows must have the same number of columns")
        self.row_width = width
        self.row_count = len(rows)
        for row in rows:
            for expression in row:
                self.add_child(expression)

    @property
    def rows(self):
        return [
            self.children[index:index + self.row_width]
            for index in range(0, len(self.children), self.row_width)
        ]

    def validate_all_columns(self):
        return True, []
