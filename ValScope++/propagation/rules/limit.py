"""Transfer rules for limit."""
from __future__ import annotations
from ast_nodes.arithmetic_node import ArithmeticNode
from ast_nodes.column_reference_node import ColumnReferenceNode
from ast_nodes.comparison_node import ComparisonNode
from ast_nodes.function_call_node import FunctionCallNode
from ast_nodes.literal_node import LiteralNode
from ast_nodes.limit_node import LimitNode
from ast_nodes.parenthesized_node import ParenthesizedNode
from ast_nodes.select_node import SelectNode
from ast_nodes.set_operation_node import SetOperationNode
from ast_nodes.subquery_node import SubqueryNode
from ast_nodes.with_node import WithNode
from ..semantic.bindings import BindingError, ScopeBindings
from ..semantic.groups import edge_role
from ..models import Requirement
from ..semantic.output_lineage import is_window
from ..utils import _same_expression, _unwrapped
from ..context import AnalysisContext

class LimitRules(AnalysisContext):
    def positive_limit_without_offset(self, query):
        if query.offset is not None:
            facts = self.proof.facts(query.offset)
            if facts.lower != 0 or facts.upper != 0:
                return False
        for limit in (query.limit, query.limit_clause):
            if limit is None:
                continue
            if isinstance(limit, LimitNode):
                if type(limit.value) is not int or limit.value < 1:
                    return False
            elif isinstance(limit, LiteralNode):
                facts = self.proof.facts(limit)
                if (facts.lower is None or facts.lower != facts.upper
                        or facts.lower < 1 or facts.lower != int(facts.lower)):
                    return False
            else:
                return False
        return True

    def scalar_without_from(self, query):
        """A scalar SELECT without FROM produces at most one row."""
        if (not isinstance(query, SelectNode) or query.from_clause is not None
                or query.group_by_clause is not None or query.having is not None):
            return False
        for item in query.projections:
            for node in self.scope_members(item.expression):
                if isinstance(node, FunctionCallNode) and (
                        is_window(node) or node.function.func_type == "aggregate"):
                    return False
                if type(node).__name__ == "Star":
                    return False
        return True

    def fixed_scalar_row(self, query):
        """Exactly one row per parameter, with no filtering or truncation."""
        return (self.scalar_without_from(query) and query.where is None
                and self.positive_limit_without_offset(query))

    def redundant_scalar_limit(self, query):
        return (self.scalar_without_from(query)
                and any(l is not None for l in (query.limit, query.limit_clause))
                and self.positive_limit_without_offset(query))

    def redundant_aggregate_limit(self, query):
        """Prove a positive LIMIT cannot truncate a local global aggregate.

        Keep this rule narrow: a single direct local aggregate, no grouping,
        HAVING or nonzero OFFSET. An aggregate containing only outer references may
        belong to an enclosing query, so spelling alone is not a proof.
        """
        if (query.group_by_clause is not None or query.having is not None
                or len(query.projections) != 1):
            return False
        limits = [node for node in (query.limit, query.limit_clause) if node is not None]
        if not limits:
            return False
        if not self.positive_limit_without_offset(query):
            return False
        aggregate = _unwrapped(query.projections[0].expression)
        if (not isinstance(aggregate, FunctionCallNode) or is_window(aggregate)
                or aggregate.function.func_type != "aggregate"):
            return False
        scope = ScopeBindings(query, self.ctes, self.index)
        for argument in aggregate.arguments:
            for node in self.index.descendants(argument):
                if isinstance(node, (SelectNode, SubqueryNode, SetOperationNode, WithNode)):
                    return False
                if isinstance(node, FunctionCallNode) and (
                        is_window(node) or node.function.func_type == "aggregate"):
                    return False
                if isinstance(node, ColumnReferenceNode):
                    try:
                        if scope.resolve(node).scope != id(query):
                            return False
                    except BindingError:
                        return False
        return True

    def constant_limit_consumer(self, query):
        """A fixed tuple repeated min(max(N-offset, 0), limit) times.

        Only membership/existence consumers are enabled here. In particular,
        empty scalar results must not be mistaken for an unchanged constant.
        """
        node = query
        parent = self.index.parent(node)
        while (isinstance(parent, ParenthesizedNode)
               or isinstance(parent, WithNode) and parent.statement is node
               or isinstance(parent, SubqueryNode) and not parent.relation_context):
            node, parent = parent, self.index.parent(parent)
        if not isinstance(parent, ComparisonNode):
            return False
        op = parent.operator.upper()
        if op not in {"EXISTS", "NOT EXISTS"} and not (
                op in {"IN", "NOT IN"} and edge_role(parent, node) in {"right", "query"}):
            return False

        def constant(expression):
            expression = _unwrapped(expression)
            if isinstance(expression, LiteralNode):
                return True
            if isinstance(expression, ArithmeticNode) and len(expression.children) == 1:
                return expression.operator in {"+", "-"} and constant(expression.left)
            return (isinstance(expression, FunctionCallNode) and expression.name.upper() == "CAST"
                    and len(expression.arguments) == 2
                    and all(constant(arg) for arg in expression.arguments))

        def count(expression):
            if isinstance(expression, LimitNode):
                return expression.value if type(expression.value) is int and expression.value >= 0 else None
            if isinstance(expression, LiteralNode):
                facts = self.proof.facts(expression)
                if (facts.lower is not None and facts.lower == facts.upper
                        and facts.lower >= 0 and facts.lower == int(facts.lower)):
                    return int(facts.lower)
            return None

        mutated = self.mutated_numeric_outputs.index.nodes.get(self.index.paths[id(query)])
        if (not isinstance(mutated, SelectNode) or not query.projections
                or len(query.projections) != len(mutated.projections)):
            return False
        if op in {"IN", "NOT IN"} and len(query.projections) != 1:
            return False
        if not all(constant(old.expression) and constant(new.expression)
                   and _same_expression(old.expression, new.expression)
                   for old, new in zip(query.projections, mutated.projections)):
            return False
        has_limit = False
        for attr in ("limit", "limit_clause", "offset"):
            old, new = getattr(query, attr), getattr(mutated, attr)
            if old is None and new is None:
                continue
            if old is None or new is None or count(old) is None or count(old) != count(new):
                return False
            has_limit |= attr != "offset"
        return has_limit

    def guard_query(self, query):
        constant_limit = False
        if query.limit is not None or query.limit_clause is not None:
            if self.redundant_scalar_limit(query):
                self.requirements.append(Requirement("redundant_limit", "scalar SELECT without FROM; positive LIMIT and zero offset", "proved"))
            elif self.redundant_aggregate_limit(query):
                self.requirements.append(Requirement("redundant_limit", "single local global aggregate; positive LIMIT and zero offset", "proved"))
            elif self.constant_limit_consumer(query):
                constant_limit = True
                self.requirements.append(Requirement("constant_limit_membership",
                    "fixed tuple and fixed nonnegative LIMIT/OFFSET; membership/existence consumer", "proved"))
            else:
                self.reject("unsupported_limit", query, "limit")
        if query.offset is not None:
            facts = self.proof.facts(query.offset)
            if not constant_limit and (facts.lower != 0 or facts.upper != 0):
                self.reject("unsupported_offset", query, "offset")
        self.windows.guard(query)
        self.projections.guard(query)
        self.guard_deterministic(query)
