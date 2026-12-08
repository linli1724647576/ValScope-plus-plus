"""Repeatability and fixed-expression proofs across query scopes."""
from __future__ import annotations
from ..semantic.grouping import grouping_expressions
from ast_nodes.arithmetic_node import ArithmeticNode
from ast_nodes.column_reference_node import ColumnReferenceNode
from ast_nodes.function_call_node import FunctionCallNode
from ast_nodes.literal_node import LiteralNode
from ast_nodes.order_by_node import OrderByNode
from ast_nodes.select_node import SelectNode
from ast_nodes.set_operation_node import SetOperationNode
from ast_nodes.subquery_node import SubqueryNode
from ast_nodes.with_node import WithNode
from ..semantic.bindings import ScopeBindings
from ..models import Requirement
from ..semantic.output_lineage import is_window
from ..utils import _same_expression, _unwrapped
from ..context import AnalysisContext

class IndependenceProofs(AnalysisContext):
    def guard_deterministic(self, root):
        nodes, seen = [], set()
        def collect(subtree):
            for node in self.members(subtree):
                if id(node) in seen:
                    continue
                seen.add(id(node))
                nodes.append(node)
                definition = self.ctes.definition(node)
                if definition is not None:
                    collect(definition.query)
        collect(root)
        # Excluded window output expressions need no value/determinism proof.
        # Inspect their semantic consumers separately in WindowColumns.guard.
        ignored = []
        for query in nodes:
            if isinstance(query, SelectNode):
                for i in self.windows.outputs(query):
                    ignored.append(self.index.paths[id(query.projections[i].expression)])
        for node in nodes:
            path = self.index.paths[id(node)]
            if any(path[:len(prefix)] == prefix for prefix in ignored):
                continue
            if isinstance(node, FunctionCallNode):
                if is_window(node):
                    continue
                if not self.functions.is_repeatable(node):
                    self.reject("unproved_determinism", node, requirements=(
                        Requirement("repeatable_function", node.name.upper(), "unknown"),))

    def fixed_group_expression(self, expression, query):
        if any(_same_expression(expression, key) for key in grouping_expressions(query)):
            return True
        if isinstance(expression, SubqueryNode):
            return self.fixed_subquery(expression.query, query)
        if isinstance(expression, (ColumnReferenceNode, SelectNode, SetOperationNode)):
            return False
        if isinstance(expression, FunctionCallNode) and expression.function.func_type in {"aggregate", "window"}:
            return False
        return all(self.fixed_group_expression(child, query) for child in expression.iter_children())

    def fixed_subquery(self, root, outer):
        """Prove a subquery depends only on fixed tables and outer group keys.

        Resolve qualified references in lexical scopes and bare ORDER BY
        output names in the current SELECT. Other unqualified references
        remain unknown without base schemas. Follow CTE dependencies too: a sibling reference
        to the edited definition must never be classified as fixed.
        """
        target = self.index.nodes[self.mutation.node_path]
        active = set()

        def visit(node, scopes):
            if node is target:
                return False
            if isinstance(node, SelectNode):
                scopes = (*scopes, ScopeBindings(node, self.ctes))
            if isinstance(node, OrderByNode) and scopes:
                query = scopes[-1].query
                for expression, _ in node.expressions:
                    reference = _unwrapped(expression)
                    if isinstance(reference, ColumnReferenceNode) and not reference.table_alias:
                        matches = [item.expression for item in query.projections
                                   if item.output_name == reference.column.name]
                        if len(matches) != 1:
                            return False
                        # Inspect the defining expression normally. Do not
                        # recursively interpret its unqualified input names
                        # as output aliases or borrow an enclosing alias.
                        if not visit(matches[0], scopes):
                            return False
                    elif not visit(expression, scopes):
                        return False
                return True
            if isinstance(node, FunctionCallNode) and node.function.func_type == "aggregate":
                # An aggregate written inside a subquery can belong to an
                # outer scope when its arguments contain only outer refs.
                # Group-key correlation alone does not make that aggregate
                # constant as rows enter/leave the outer group.
                for argument in node.arguments:
                    for reference in self.scope_members(argument):
                        if isinstance(reference, ColumnReferenceNode) and not any(
                            reference.table_alias and any(scope.table(s) == reference.table_alias
                                                          for s in scope.sources)
                            for scope in scopes
                        ):
                            return False
            if isinstance(node, ColumnReferenceNode):
                if not node.table_alias:
                    return False
                for scope in reversed(scopes):
                    sources = [s for s in scope.sources if scope.table(s) == node.table_alias]
                    if sources:
                        if len(sources) != 1:
                            return False
                        names = scope.output_names(sources[0])
                        return names is None or names.count(node.column.name) == 1
                return any(_same_expression(node, key) for key in grouping_expressions(outer))
            definition = self.ctes.definition(node)
            if definition is not None:
                if id(definition) in active:
                    return False
                active.add(id(definition))
                # A CTE definition has its own lexical query scopes.
                fixed = visit(definition.query, ())
                active.remove(id(definition))
                if not fixed:
                    return False
            return all(visit(child, scopes) for child in node.iter_children())

        return visit(root, ())

    def prove_fixed_nested(self, root, changed, *, ignore_window_outputs=False):
        """Prove independence and repeatability in every lexical query scope.

        CTE definitions are followed from references, including indirect ones.
        A fixed dependency graph alone is insufficient for window outputs or
        arbitrary LIMIT selections: their result must also be repeatable.
        """
        target = self.index.nodes[self.mutation.node_path]
        active, proved = set(), set()

        def fail(subject, node, reason="unsupported_nested_scope_expression"):
            requirement = Requirement("fixed_nested_expression", subject, "unknown")
            self.requirements.append(requirement)
            self.reject(reason, node, "expression", (requirement,))

        def order_expression(expression, scope):
            reference = _unwrapped(expression)
            if isinstance(reference, ColumnReferenceNode) and not reference.table_alias:
                matches = [p.expression for p in scope.query.projections
                           if p.output_name == reference.column.name]
                if len(matches) > 1:
                    fail("ambiguous ORDER BY alias", expression)
                if matches:
                    return matches[0]
            if isinstance(reference, LiteralNode) and str(reference.value).isdigit():
                position = int(reference.value)
                if 1 <= position <= len(scope.query.projections):
                    return scope.query.projections[position - 1].expression
            return expression

        def constant(expression):
            expression = _unwrapped(expression)
            if isinstance(expression, LiteralNode):
                return True
            if isinstance(expression, (ArithmeticNode, FunctionCallNode)):
                return (not isinstance(expression, FunctionCallNode) or (
                    not is_window(expression) and expression.function.func_type != "aggregate"
                    and self.functions.is_repeatable(expression))) and all(
                        constant(child) for child in expression.iter_children())
            return False

        def visit(node, scope=None):
            omitted = set()
            if node is target:
                fail("references mutated definition", node)
            if isinstance(node, WithNode):
                visit(node.statement, scope)
                return
            if isinstance(node, SelectNode):
                scope = ScopeBindings(node, self.ctes, self.index)
                if ignore_window_outputs:
                    # Whole-row DISTINCT may consume omitted window values.
                    # Explicit filter/group/join consumers remain guarded.
                    self.windows.guard(node)
                    omitted = {id(node.projections[i]) for i in self.windows.outputs(node)}
                if node.limit is not None or node.limit_clause is not None or node.offset is not None:
                    keys = [order_expression(expr, scope) for expr, _ in node.order_by]
                    # Sorting on every nonconstant output makes all boundary
                    # ties identical as projected tuples, including duplicates.
                    if not (self.redundant_aggregate_limit(node) or self.redundant_scalar_limit(node)) and not all(
                        constant(p.expression) or any(_same_expression(p.expression, key)
                                                     for key in keys)
                        for p in node.projections
                    ):
                        fail("unproved LIMIT/OFFSET output repeatability", node,
                             "unproved_nested_repeatability")
            if isinstance(node, OrderByNode):
                if scope is None:
                    fail("missing ORDER BY scope", node)
                for expression, _ in node.expressions:
                    visit(order_expression(expression, scope), scope)
                return
            if isinstance(node, ColumnReferenceNode):
                if scope is None:
                    fail("missing column scope", node)
                # Without base-table column names, an unqualified correlated
                # name could be mistaken for a local base column by resolve().
                if (not node.table_alias and scope.outer_scope() is not None
                        and any(scope.output_names(s) is None for s in scope.sources)):
                    fail("unproved unqualified column ownership", node)
                if scope.resolve(node) in changed:
                    fail("references changed column", node)
                return
            if isinstance(node, FunctionCallNode):
                if is_window(node):
                    fail("unproved window output repeatability", node,
                         "unproved_nested_repeatability")
                if not self.functions.is_repeatable(node):
                    fail("unproved function repeatability: " + node.name, node,
                         "unproved_determinism")
                if node.function.func_type == "aggregate" and scope is not None:
                    references = [n for arg in node.arguments for n in self.scope_members(arg)
                                  if isinstance(n, ColumnReferenceNode)]
                    if references and not any(scope.resolve(n).scope == id(scope.query)
                                              for n in references):
                        fail("aggregate belongs to an outer query", node)
            definition = self.ctes.definition(node)
            if definition is not None:
                if id(definition) in active:
                    fail("cyclic CTE dependency", node)
                if id(definition) not in proved:
                    active.add(id(definition))
                    visit(definition.query)
                    active.remove(id(definition))
                    proved.add(id(definition))
            if type(node).__name__ == "Star":
                owner = self.index.parent(node)
                if not isinstance(owner, FunctionCallNode) or owner.name.upper() != "COUNT":
                    fail("unresolved star dependencies", node)
            for child in node.iter_children():
                if id(child) in omitted:
                    continue
                if (ignore_window_outputs and isinstance(node, SelectNode)
                        and child is node.order_by_clause
                        and node.limit is None and node.limit_clause is None and node.offset is None):
                    continue
                visit(child, scope)

        visit(root)
        self.requirements.append(Requirement("fixed_nested_expression",
            ".".join(map(str, self.index.paths[id(root)])), "proved"))
