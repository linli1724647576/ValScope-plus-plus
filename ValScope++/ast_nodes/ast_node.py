"""Defines the abstract base node used by all custom SQL AST node types."""

#ASTNode Base Class Definition
import string
import random
import copy
from typing import List, Dict, Any, Optional, Set
from data_structures.node_type import NodeType

class ASTNode:
    """ASTNode Base Class"""

    def __init__(self, node_type: NodeType):
        self.id = self._generate_id()
        self.node_type = node_type
        self.children: List[ASTNode] = []
        self.parent: Optional[ASTNode] = None
        self.metadata: Dict[str, Any] = {}  #Storage Node Specific Information

    def _generate_id(self) -> str:
        """Generate Unique Node IDs"""
        return 'node_' + ''.join(random.choices(
            string.ascii_lowercase + string.digits, k=8
        ))

    def add_child(self, child: 'ASTNode') -> None:
        """Add Child Node"""
        self.children.append(child)
        child.parent = self

    @property
    def meta(self) -> Dict[str, Any]:
        """Mutation metadata compatibility shared by generated and parsed ASTs."""
        return self.metadata

    def copy(self) -> 'ASTNode':
        """Return a detached deep copy with parent links rebuilt."""
        original_parent = self.parent
        self.parent = None
        try:
            cloned = copy.deepcopy(self)
        finally:
            self.parent = original_parent
        cloned._rebind_parents(None)
        return cloned

    def _rebind_parents(self, parent: Optional['ASTNode']) -> 'ASTNode':
        self.parent = parent
        for child in self.iter_children():
            child._rebind_parents(self)
        return self

    def bind_parents(self, parent: Optional['ASTNode'] = None) -> 'ASTNode':
        return self._rebind_parents(parent)

    def iter_children(self):
        """Iterate structural children without yielding the parent link."""
        seen = set()
        for child in self.children:
            if isinstance(child, ASTNode) and id(child) not in seen:
                seen.add(id(child))
                yield child
        for name, value in vars(self).items():
            if name in {"parent", "children", "metadata"}:
                continue
            if isinstance(value, ASTNode) and id(value) not in seen:
                seen.add(id(value))
                yield value
            elif isinstance(value, list):
                for item in value:
                    candidate = item[0] if isinstance(item, tuple) and item else item
                    if isinstance(candidate, ASTNode) and id(candidate) not in seen:
                        seen.add(id(candidate))
                        yield candidate

    def walk(self):
        yield self
        for child in self.iter_children():
            yield from child.walk()

    def find_all(self, node_type):
        return (node for node in self.walk() if isinstance(node, node_type))

    def replace_child(self, old: 'ASTNode', new: Optional['ASTNode']) -> bool:
        for index, child in enumerate(self.children):
            if child is old:
                if new is None:
                    del self.children[index]
                else:
                    self.children[index] = new
                    new.parent = self
                old.parent = None
                break
        for name, value in vars(self).items():
            if name in {"parent", "children", "metadata"}:
                continue
            if value is old:
                setattr(self, name, new)
                if new is not None:
                    new.parent = self
                old.parent = None
                return True
            if isinstance(value, list):
                for index, item in enumerate(value):
                    if item is old:
                        if new is None:
                            del value[index]
                        else:
                            value[index] = new
                            new.parent = self
                        old.parent = None
                        return True
                    if isinstance(item, tuple) and item and item[0] is old:
                        if new is None:
                            del value[index]
                        else:
                            value[index] = (new, *item[1:])
                            new.parent = self
                        old.parent = None
                        return True
        return old.parent is None

    def replace(self, new: 'ASTNode') -> 'ASTNode':
        if self.parent is None or not self.parent.replace_child(self, new):
            raise ValueError("Cannot replace a detached AST node")
        return new

    def transform(self, callback):
        for child in list(self.iter_children()):
            replacement = child.transform(callback)
            if replacement is not child:
                self.replace_child(child, replacement)
        transformed = callback(self) or self
        if not isinstance(transformed, ASTNode):
            raise TypeError("AST transform callbacks must return ASTNode or None")
        return transformed

    def to_sql(self, dialect=None) -> str:
        """Render through the supplied or currently active dialect."""
        if dialect is None or isinstance(dialect, str):
            from data_structures.db_dialect import get_current_dialect

            dialect = get_current_dialect()
        return dialect.render(self)

    def sql(self, dialect=None) -> str:
        return self.to_sql(dialect)

    def get_descendants(self) -> List['ASTNode']:
        """Get all descendant nodes"""
        descendants = []
        for child in self.children:
            descendants.append(child)
            descendants.extend(child.get_descendants())
        return descendants

    def contains_window_function(self) -> bool:
        """Checks if a node or its child nodes contain window functions"""
        if self.node_type == NodeType.FUNCTION_CALL:
            if self.metadata.get('func_type') == 'window':
                return True

        for child in self.children:
            if child.contains_window_function():
                return True

        return False

    def contains_aggregate_function(self) -> bool:
        """Checks if a node or its child nodes contain aggregate functions"""
        if self.node_type == NodeType.FUNCTION_CALL:
            if self.metadata.get('func_type') == 'aggregate':
                return True

        for child in self.children:
            if child.contains_aggregate_function():
                return True

        return False

    def get_referenced_columns(self) -> Set[str]:
        """Collect referenced columns from this node and its descendants."""
        columns = set()
        column = getattr(self, "column", None)
        table_alias = getattr(self, "table_alias", None)
        if column is not None and table_alias:
            columns.add(f"{table_alias}.{column.name}")
        for child in self.children:
            if hasattr(child, "get_referenced_columns"):
                columns.update(child.get_referenced_columns())
        return columns


def render_node_for_diagnostics(node: "ASTNode") -> str:
    """Render a node for validation messages through the active dialect."""
    from data_structures.db_dialect import get_current_dialect

    return get_current_dialect().render(node)
