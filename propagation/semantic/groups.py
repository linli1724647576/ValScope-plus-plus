"""Non-mutating semantic views over a canonical, identity-deduplicated AST.

An expression group owns a whole expression, not one model per syntax node.
A query group owns its SELECT clauses and composes its child-group contracts.
JOIN groups consume the left prefix supplied by their owning FROM/query group.
"""

from ast_nodes.arithmetic_node import ArithmeticNode
from ast_nodes.comparison_node import ComparisonNode
from ast_nodes.function_call_node import FunctionCallNode
from ast_nodes.join_node import JoinNode
from ast_nodes.logical_node import LogicalNode
from ast_nodes.select_node import SelectNode
from ast_nodes.set_operation_node import SetOperationNode
from ast_nodes.subquery_node import SubqueryNode
from ast_nodes.with_node import WithNode

from ..models import InputPort, NodeGroup


def edge_role(parent, child):
    if isinstance(parent, SelectNode):
        for role, attr in (("from", "from_clause"), ("where", "where"),
                           ("having", "having"), ("group_by", "group_by_clause"),
                           ("order_by", "order_by_clause"), ("limit", "limit"),
                           ("limit", "limit_clause"), ("offset", "offset")):
            if child is getattr(parent, attr, None):
                return role
        if any(child is p for p in parent.projections):
            return "projection"
    if isinstance(parent, SetOperationNode):
        return "left" if child is parent.left else "right"
    if isinstance(parent, JoinNode):
        return "on" if child is parent.condition else "right_relation"
    if isinstance(parent, SubqueryNode):
        return "query"
    if isinstance(parent, ComparisonNode):
        if child is getattr(parent, "query", None):
            return "query"
        return "left" if child is parent.left else "right"
    if isinstance(parent, WithNode):
        return "statement" if child is parent.statement else "cte_definition"
    if type(parent).__name__ == "SelectItem":
        return "projection"
    if type(parent).__name__ == "FromNode":
        return "join" if isinstance(child, JoinNode) else "relation"
    if isinstance(parent, (LogicalNode, ArithmeticNode)):
        return "left" if child is parent.left else "right"
    return type(parent).__name__


def _kind(node, current_kind):
    if isinstance(node, SelectNode):
        return "query_block"
    if isinstance(node, SetOperationNode):
        return "set_operation"
    if isinstance(node, JoinNode):
        return "join"
    if isinstance(node, SubqueryNode):
        return "subquery"
    if isinstance(node, WithNode):
        return "with"
    if current_kind not in {"predicate", "expression"}:
        if isinstance(node, (ComparisonNode, LogicalNode)):
            return "predicate"
        if isinstance(node, (ArithmeticNode, FunctionCallNode)):
            return "expression"
    return None


class GroupIndex:
    """Parent links in the parser may alias a query twice; use first ownership.

    Paths use the same traversal as Mutator. No AST is rewritten or annotated.
    """

    def __init__(self, root):
        self.root = root
        self.nodes = {}
        self.paths = {}
        self.parents = {}
        self.owners = {}
        pending = {}

        def visit(node, path, parent, owner):
            if id(node) in self.paths:
                return
            self.nodes[path] = node
            self.paths[id(node)] = path
            self.parents[id(node)] = parent
            kind = _kind(node, pending[owner]["kind"] if owner else None)
            if owner is None or kind:
                group_id = "group:" + (".".join(map(str, path)) or "root")
                pending[group_id] = dict(
                    group_id=group_id, kind=kind or "unsupported", root=node,
                    root_path=path, members=[], input_ports=[], parent_group=owner,
                )
                if owner:
                    pending[owner]["input_ports"].append(InputPort(
                        edge_role(parent, node), self.paths[id(parent)], group_id))
                owner = group_id
            self.owners[id(node)] = owner
            pending[owner]["members"].append(node)
            for index, child in enumerate(node.iter_children()):
                visit(child, (*path, index), node, owner)

        visit(root, (), None, None)
        self.groups = {key: NodeGroup(**{
            **value, "members": tuple(value["members"]),
            "input_ports": tuple(value["input_ports"]),
        }) for key, value in pending.items()}

    def parent(self, node):
        return self.parents[id(node)]

    def group(self, node):
        return self.groups[self.owners[id(node)]]

    def direct_child(self, ancestor, node):
        while self.parent(node) is not ancestor:
            node = self.parent(node)
            if node is None:
                raise ValueError("Node does not belong to this ancestor")
        return node

    def descendants(self, node):
        path = self.paths[id(node)]
        return (n for p, n in self.nodes.items() if p[:len(path)] == path)
