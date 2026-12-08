"""Mutation-specific proofs for windows whose input rows and values stay fixed."""
from ..semantic.grouping import grouping_expressions, is_grouped
from ast_nodes.column_reference_node import ColumnReferenceNode
from ast_nodes.function_call_node import FunctionCallNode
from ast_nodes.select_node import SelectNode
from ast_nodes.set_operation_node import SetOperationNode
from ast_nodes.subquery_node import SubqueryNode
from ast_nodes.with_node import WithNode
from sql_generation.dialects.registry import get_dialect

from ..context import AnalysisContext
from ..models import Requirement
from ..semantic.bindings import BindingError, ScopeBindings
from ..semantic.groups import edge_role
from ..semantic.output_lineage import is_window
from ..utils import _same_expression, _unwrapped


class WindowStabilityProofs(AnalysisContext):
    def prepare_query_windows(self, query, child=None, state=None, *, changed=None):
        """Prove fixed windows before their output consumers are guarded.

        Row edits are deliberately excluded. A projection edit leaves the window
        input fixed; a FROM value edit also needs fixed WHERE/HAVING/group keys.
        Only supported functions with repeatable peer semantics can be fixed.
        """
        windows = [n for item in query.projections for n in self.scope_members(item.expression)
                   if is_window(n)]
        if not windows:
            return
        # A shared definition is composed through several partial effects.
        # Do not retain a proof established for only one reference's effect.
        if any(len(refs) > 1 for refs in self.ctes.references.values()):
            return
        scope = ScopeBindings(query, self.ctes, self.index)
        aliases = set()
        if changed is None:
            if state is None or state.set_direction is not None or state.excluded_columns:
                return
            role = edge_role(query, child)
            if role == "projection":
                if state.domain != "scalar":
                    return
                changed = {}
                aliases.add(child.output_name)
            elif role == "from" and state.has_value_changes:
                changed = self.join_changes.get(id(query.from_clause))
                if changed is None:
                    if len(scope.sources) != 1:
                        return
                    changed = {scope.output(scope.sources[0], i): state.direction_for(i)
                               for i in state.value_columns}
            else:
                return
        else:
            changed = dict(changed)

        # Excluded source values can vary even when they have no value sign.
        uncertain = set(changed)
        for source in scope.sources:
            inner = scope.source_query(source)
            if inner is not None:
                uncertain.update(scope.output(source, i) for i in self.excluded_outputs(inner))
        target = self.index.nodes[self.mutation.node_path]

        def fixed(expression):
            if expression is None:
                return True
            if expression is target:
                return False
            if isinstance(expression, (SubqueryNode, SelectNode, SetOperationNode, WithNode)):
                return False
            if isinstance(expression, ColumnReferenceNode):
                if not expression.table_alias and expression.column.name in aliases:
                    return False
                if (not expression.table_alias and scope.outer_scope() is not None
                        and any(scope.output_names(s) is None for s in scope.sources)):
                    return False
                try:
                    return scope.resolve(expression) not in uncertain
                except BindingError:
                    return False
            if isinstance(expression, FunctionCallNode):
                if is_window(expression):
                    return id(expression) in self.windows.fixed_windows
                if not self.functions.is_repeatable(expression):
                    return False
            return all(fixed(c) for c in expression.iter_children())

        # Sibling aliases can hide a changing projection behind a locally
        # resolvable input name. Do not borrow that input's fixedness.
        while True:
            previous = set(aliases)
            aliases.update(item.output_name for item in query.projections
                           if item.output_name and not fixed(item.expression))
            if aliases == previous:
                break
        if not all(fixed(e) for e in (query.where, query.having, *grouping_expressions(query))):
            return
        dialect = get_dialect(self.mutation.dialect) if self.mutation.dialect else None
        if dialect is None:
            return
        for window in windows:
            if window is target or not all(fixed(arg) for arg in window.arguments):
                continue
            # Window partition/order expressions are retained as SQL metadata
            # by the canonical AST. Parse them without changing the original.
            try:
                partition = window.metadata.get("partition_by", [])
                ordering = window.metadata.get("order_by", [])
                partition_nodes = ([p.expression for p in dialect.parse_one(
                    "SELECT " + ", ".join(partition)).projections] if partition else [])
                order_nodes = ([e for e, _ in dialect.parse_one(
                    "SELECT 1 ORDER BY " + ", ".join(ordering)).order_by] if ordering else [])
            except (ValueError, TypeError):
                continue
            frame = getattr(window, "window_frame", None)
            if not all(fixed(e) for e in (*partition_nodes, *order_nodes)) or frame is not None and not fixed(frame):
                continue
            # GROUP BY supplies a declared unique identity for its output
            # rows. Requiring direct keys avoids alias/ordinal interpretation.
            total_order = is_grouped(query) and all(
                isinstance(_unwrapped(key), ColumnReferenceNode)
                and any(_same_expression(key, e) for e in (*partition_nodes, *order_nodes))
                for key in grouping_expressions(query))
            name = window.name.upper()
            peer_stable = name in {"RANK", "DENSE_RANK", "PERCENT_RANK", "CUME_DIST"}
            aggregate = name in {"COUNT", "MIN", "MAX", "SUM", "AVG"}
            whole_partition = (frame is not None and frame.start.kind == "UNBOUNDED PRECEDING"
                               and frame.end is not None and frame.end.kind == "UNBOUNDED FOLLOWING")
            if aggregate:
                peer_stable = frame is None or frame.unit == "RANGE" or whole_partition
            ordered = name in {"ROW_NUMBER", "NTILE", "LAG", "LEAD", "FIRST_VALUE", "LAST_VALUE", "NTH_VALUE"}
            if not peer_stable and not (total_order and (aggregate or ordered)):
                continue
            self.windows.mark_fixed(window)
            self.requirements.append(Requirement("fixed_window", name + ": fixed input and repeatable ordering", "proved"))
