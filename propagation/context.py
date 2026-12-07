"""Per-candidate analysis context and common state operations."""
from __future__ import annotations
from ast_nodes.select_node import SelectNode
from ast_nodes.set_operation_node import SetOperationNode
from ast_nodes.subquery_node import SubqueryNode
from ast_nodes.with_node import WithNode
from sql_generation.dialects.functions.base import DialectFunctionMapper
from sql_generation.dialects.registry import get_dialect
from .semantic.ctes import CteBindings
from .semantic.groups import GroupIndex, edge_role
from .semantic.output_lineage import OutputColumns, WindowColumns
from .proof.schema import SchemaFacts, SchemaProofContext
from .proof.types import NumericOutputs
from .utils import _Reject

class AnalysisContext:
    def __init__(self, mutation, proof, schema=None):
        self.mutation, self.proof = mutation, proof
        self.index = GroupIndex(mutation.original_ast)
        self.trace = []
        self.requirements = []
        self.ctes = CteBindings(mutation.original_ast)
        # Input positions remain relative to their source until SELECT maps
        # names into its own output positions. JOIN has no positional schema.
        self.value_sources = {}
        self.join_changes = {}
        self.numeric_outputs = NumericOutputs(schema or SchemaFacts(), self.ctes, self.index)
        mutated_index = GroupIndex(mutation.mutated_ast)
        self.mutated_numeric_outputs = NumericOutputs(schema or SchemaFacts(),
            CteBindings(mutation.mutated_ast), mutated_index)
        if schema is not None:
            self.proof = SchemaProofContext(proof, schema, self.index, self.ctes, mutation)
        self.windows = WindowColumns(self.ctes, index=self.index)
        self.projections = OutputColumns(self.ctes, track_windows=False, label="projection", index=self.index)
        self.functions = (get_dialect(mutation.dialect).functions if mutation.dialect
                          else DialectFunctionMapper())

    def reject(self, reason, node, role="local", requirements=()):
        raise _Reject(reason, node, role, requirements)

    def require(self, node, kind, subject, owner):
        requirement = self.proof.require(node, kind, subject)
        self.requirements.append(requirement)
        if requirement.status != "proved":
            self.reject("unproved_" + kind, owner, requirements=(requirement,))

    def members(self, root):
        return (node for node in self.index.descendants(root) if id(node) in self.ctes.live)

    def scope_members(self, root):
        """Visit an expression without importing nested queries' aggregates."""
        yield root
        if isinstance(root, (SubqueryNode, SelectNode, SetOperationNode, WithNode)):
            return
        for child in root.iter_children():
            yield from self.scope_members(child)

    def in_excluded_projection(self, node):
        child = node
        parent = self.index.parent(child)
        while parent is not None:
            if isinstance(parent, SelectNode):
                if edge_role(parent, child) != "projection":
                    return False
                return any(child is parent.projections[i] for i in self.windows.outputs(parent))
            child, parent = parent, self.index.parent(parent)
        return False

    def excluded_outputs(self, root):
        return tuple(sorted(set(self.windows.outputs(root)) | set(self.projections.outputs(root))))

    def merge(self, directions, node):
        changed = {d for d in directions if d is not None}
        if len(changed) > 1:
            self.reject("conflicting_directions", node)
        return next(iter(changed), None)
