"""Implements subquery AST nodes and projected column alias tracking."""

#SubqueryNode Class Definition - Subquery Node
from typing import Set, Optional, Dict, Tuple, List
from .ast_node import ASTNode
from data_structures.node_type import NodeType
from .column_reference_node import ColumnReferenceNode
from .function_call_node import FunctionCallNode
from .case_node import CaseNode
from .arithmetic_node import ArithmeticNode
from .set_operation_node import SetOperationNode

class SubqueryNode(ASTNode):
    """Subquery Node - Enhanced，Manage internal column alias mappings"""

    def __init__(
        self,
        select_node: 'SelectNode',
        alias="",
        relation_context: bool = False,
        column_aliases=None,
    ):
        super().__init__(NodeType.SUBQUERY)
        self.select_node = select_node
        self.query = select_node
        self.alias_node = alias if hasattr(alias, "parts") else None
        self.alias = alias.parts[-1] if self.alias_node is not None else str(alias or "")
        self.column_alias_nodes = list(column_aliases or [])
        self.column_aliases = [
            item.parts[-1] if hasattr(item, "parts") else str(item)
            for item in self.column_alias_nodes
        ]
        self.relation_context = relation_context
        self.add_child(select_node)
        self.metadata = {
            'alias': alias,
            'is_aggregate': False  #Subquery itself is not an aggregate
        }

        #Create subquery column alias mapping: alias - > (column_name, data_type, category)
        self.column_alias_map = self._build_column_alias_map(select_node)
        if self.column_aliases:
            source_columns = list(self.column_alias_map.values())
            self.column_alias_map = {
                name: (
                    source_columns[index]
                    if index < len(source_columns)
                    else (name, "unknown", "any")
                )
                for index, name in enumerate(self.column_aliases)
            }

    def _build_column_alias_map(self, select_node: 'SelectNode') -> Dict[str, Tuple[str, str, str]]:
        """Build full subquery column alias mapping，Make sure all expressions have aliases"""
        alias_map = {}
        select_node = self._first_select_branch(select_node)
        if select_node is None:
            return alias_map
        if not hasattr(select_node, "projections") and not hasattr(select_node, "select_expressions"):
            return alias_map
        if getattr(select_node, "parsed_mode", False):
            expressions = [
                (item.expression, item.alias.parts[-1] if item.alias else "")
                for item in select_node.projections
            ]
        else:
            expressions = select_node.select_expressions
        for i, (expr, expr_alias) in enumerate(expressions):
            #Generate default alias for expressions without explicit aliases
            alias = expr_alias if expr_alias else f"col_{i + 1}"

            if isinstance(expr, ColumnReferenceNode):
                alias_map[alias] = (
                    expr.column.name,
                    expr.column.data_type,
                    expr.column.category
                )
            elif isinstance(expr, FunctionCallNode):
                alias_map[alias] = (
                    alias,  #Function result has no original column name
                    expr.metadata.get('return_type', 'unknown'),
                    self._get_category_from_type(expr.metadata.get('return_type', 'unknown'))
                )
            elif isinstance(expr, CaseNode):
                #Try to infer the type from the case result
                result_type = 'unknown'
                result_category = 'any'
                if expr.when_clauses:
                    first_result = expr.when_clauses[0][1]
                    result_type = first_result.metadata.get('data_type', 'unknown')
                    result_category = first_result.metadata.get('category', 'any')
                alias_map[alias] = (alias, result_type, result_category)
            elif isinstance(expr, ArithmeticNode):
                #Arithmetic results are usually numeric
                alias_map[alias] = (alias, 'numeric', 'numeric')
            else:
                metadata = getattr(expr, 'metadata', {})
                alias_map[alias] = (
                    alias,
                    metadata.get('data_type', 'unknown'),
                    metadata.get('category', 'any')
                )
        return alias_map

    def _first_select_branch(self, query_node):
        while isinstance(query_node, SetOperationNode):
            if not query_node.queries:
                return None
            query_node = query_node.queries[0]
        return query_node

    def _query_branches(self, query_node):
        if isinstance(query_node, SetOperationNode):
            branches = []
            for query in query_node.queries:
                branches.extend(self._query_branches(query))
            return branches
        return [query_node]

    def _get_category_from_type(self, data_type: str) -> str:
        """Infer Categories from Data Types"""
        data_type = data_type.lower()
        if data_type in ['int', 'integer', 'bigint', 'smallint', 'tinyint', 'float', 'double', 'decimal', 'numeric', 'real']:
            return 'numeric'
        elif data_type in ['varchar', 'string', 'char', 'text', 'longtext', 'mediumtext', 'tinytext']:
            return 'string'
        elif data_type in ['date', 'datetime', 'timestamp', 'time']:
            return 'datetime'
        elif data_type in ['json']:
            return 'json'
        elif data_type in [
            'binary', 'varbinary', 'blob', 'longblob', 'mediumblob', 'tinyblob',
            'geometry', 'point', 'linestring', 'polygon', 'multipoint',
            'multilinestring', 'multipolygon', 'geometrycollection'
        ]:
            return 'binary'
        elif data_type in ['boolean', 'bool']:
            return 'boolean'
        return 'any'

    def get_defined_aliases(self) -> Set[str]:
        """Get all table aliases defined in this subquery（Include internal subqueries）"""
        aliases = {self.alias}
        for branch in self._query_branches(self.select_node):
            if hasattr(branch, "get_defined_aliases"):
                aliases.update(branch.get_defined_aliases())
        return aliases

    def has_column_alias(self, alias: str) -> bool:
        """Checks if the subquery contains the specified column alias"""
        return alias in self.column_alias_map

    def get_column_alias_info(self, alias: str) -> Optional[Tuple[str, str, str]]:
        """Get column alias information：(Original column name, data type, category)"""
        return self.column_alias_map.get(alias)

    def validate_inner_columns(self) -> Tuple[bool, List[str]]:
        """Verify that the column references inside the subquery are valid"""
        errors = []
        for branch in self._query_branches(self.select_node):
            if not hasattr(branch, "validate_all_columns"):
                continue
            valid, branch_errors = branch.validate_all_columns()
            if not valid:
                errors.extend(branch_errors)
        return not errors, errors
    
    def collect_table_aliases(self) -> Set[str]:
        """Return aliases visible to the parent query block.

        A subquery is a query-block boundary: table aliases referenced inside the
        subquery are not visible to the parent expression that contains it.
        Inner aliases are validated through validate_inner_columns().
        """
        return set()

    def get_direct_correlated_outer_references(self) -> List[ColumnReferenceNode]:
        """Return outer references owned by this query block only."""
        references = []

        def visit(node, local_aliases):
            if isinstance(node, SubqueryNode):
                return
            if isinstance(node, ColumnReferenceNode):
                if (
                    node.metadata.get("correlated_outer_reference")
                    and node.table_alias not in local_aliases
                ):
                    references.append(node)
                return
            for child in node.iter_children():
                visit(child, local_aliases)

        for branch in self._query_branches(self.select_node):
            from_clause = getattr(branch, "from_clause", None)
            local_aliases = (
                from_clause.get_all_aliases()
                if from_clause and hasattr(from_clause, "get_all_aliases")
                else set()
            )
            visit(branch, local_aliases)
        return references
        
    def columns(self):
        """Provide columns method，Avoid AttributeError errors"""
        return self.column_alias_map.values()
    
    def repair_columns(self, from_node: 'FromNode') -> None:
        """Fix column references inside subqueries
        Caution：This method does not use the passed in from_node parameter，Instead, use the subquery's own from clause
        to avoid external modifications inadvertently affecting subquery internal column references
        """
        #Column reference repair process for fully isolated subqueries
        #Ensure that you only use subqueries of your own from clause and do not use any information from external queries
        for branch in self._query_branches(self.select_node):
            if hasattr(branch, "repair_invalid_columns"):
                branch.repair_invalid_columns()
