"""Conservative numeric-output proof for order-preserving UNION ALL coercion."""

from ast_nodes.arithmetic_node import ArithmeticNode
from ast_nodes.column_reference_node import ColumnReferenceNode
from ast_nodes.function_call_node import FunctionCallNode
from ast_nodes.literal_node import LiteralNode
from ast_nodes.parenthesized_node import ParenthesizedNode
from ast_nodes.select_node import SelectNode
from ast_nodes.set_operation_node import SetOperationNode
from ast_nodes.subquery_node import SubqueryNode
from ast_nodes.values_node import ValuesNode
from ast_nodes.with_node import WithNode

from ..semantic.bindings import ScopeBindings


def numeric_type(name):
    base = str(name).upper().split('(')[0].strip()
    return base in {
        'NUMBER', 'NUMERIC', 'DECIMAL', 'DEC', 'INTEGER', 'INT', 'TINYINT',
        'SMALLINT', 'MEDIUMINT', 'BIGINT', 'HUGEINT', 'UTINYINT', 'USMALLINT',
        'UINTEGER', 'UBIGINT', 'UHUGEINT', 'FLOAT', 'REAL', 'DOUBLE',
        'DOUBLE PRECISION', 'INT2', 'INT4', 'INT8', 'FLOAT4', 'FLOAT8',
    }


class NumericOutputs:
    def __init__(self, schema, ctes, index):
        self.schema, self.ctes, self.index = schema, ctes, index
        self.active = set()

    def output(self, query, position):
        if isinstance(query, WithNode):
            return self.output(query.statement, position)
        if isinstance(query, SetOperationNode):
            return bool(query.queries) and all(self.output(q, position) for q in query.queries)
        if isinstance(query, ValuesNode):
            return (0 <= position < query.row_width
                    and all(self.expression(row[position]) for row in query.rows))
        return (isinstance(query, SelectNode) and position < len(query.projections)
                and self.expression(query.projections[position].expression))

    def expression(self, node):
        if id(node) in self.active:
            return False
        self.active.add(id(node))
        try:
            if isinstance(node, ParenthesizedNode):
                return self.expression(node.expression)
            if isinstance(node, LiteralNode):
                return numeric_type(node.data_type) or str(node.value).upper() == 'NULL'
            if isinstance(node, SubqueryNode):
                return self.output(node.query, 0)
            if isinstance(node, ColumnReferenceNode):
                query = self.index.parent(node)
                while query is not None and not isinstance(query, SelectNode):
                    query = self.index.parent(query)
                if query is None:
                    return False
                scope = ScopeBindings(query, self.ctes, self.index)
                binding = scope.resolve(node)
                while id(scope.query) != binding.scope:
                    scope = scope.outer_scope()
                    if scope is None:
                        return False
                sources = [s for s in scope.sources if scope.table(s) == binding.table]
                if len(sources) != 1:
                    return False
                source = sources[0]
                inner = scope.source_query(source)
                if inner is not None:
                    names = scope.output_names(source)
                    return names.count(binding.column) == 1 and self.output(inner, names.index(binding.column))
                types = self.schema.column_types(source)
                return numeric_type(types.get(binding.column, 'unknown')) if types else numeric_type(node.column.data_type)
            if isinstance(node, ArithmeticNode):
                return node.operator in {'+', '-', '*', '/', '%'} and all(
                    self.expression(c) for c in node.iter_children())
            if isinstance(node, FunctionCallNode):
                name = node.name.upper()
                if name == 'CAST' and len(node.arguments) == 2:
                    return numeric_type(node.arguments[1].value)
                if name in {'COUNT', 'AVG', 'SUM', 'STDDEV_SAMP', 'STDDEV_POP', 'VAR_SAMP',
                            'VAR_POP', 'BIT_AND', 'BIT_OR', 'BIT_XOR', 'EXTRACT', 'DATE_DIFF'}:
                    return True
                if name in {'MIN', 'MAX', 'ABS', 'CEIL', 'CEILING', 'FLOOR', 'ROUND',
                            'SQRT', 'SIN', 'COS', 'TAN', 'DEGREES', 'RADIANS', 'TRUNC'}:
                    return bool(node.arguments) and self.expression(node.arguments[0])
            return False
        finally:
            self.active.remove(id(node))
