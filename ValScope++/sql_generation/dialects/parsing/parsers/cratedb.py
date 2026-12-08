"""CrateDB SQL parser."""

from ast_nodes.column_reference_node import ColumnReferenceNode
from ast_nodes.function_call_node import FunctionCallNode

from ..parser import SQLParser


class CrateDBParser(SQLParser):
    PRECEDENCE = {
        **SQLParser.PRECEDENCE,
        "ILIKE": 30,
        "~": 30,
        "!~": 30,
        "~*": 30,
        "!~*": 30,
    }

    supports_values = True
    supports_join_using = True
    supports_standard_fetch = True
    supports_group_by_all = True

    def __init__(self):
        super().__init__(identifier_quotes=('"',))

    def _parse_postfix(self, expression):
        # CURRENT_SCHEMA is a CrateDB keyword expression, not a relation
        # column.  Treating it as a column makes a WHERE checkpoint expose an
        # output named CURRENT_SCHEMA, which then collides with the keyword in
        # an outer GROUP BY/HAVING query.
        if (
            isinstance(expression, ColumnReferenceNode)
            and not expression.table_alias
            and not any(getattr(expression, "quotes", []))
            and expression.column.name.upper() == "CURRENT_SCHEMA"
        ):
            return FunctionCallNode("SCHEMA", [])
        return expression
