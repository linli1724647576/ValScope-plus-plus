"""SELECT generation driven by GrammarSpec."""

from ast_nodes import AliasReferenceNode, ColumnReferenceNode, FunctionCallNode, GroupByNode, LiteralNode, OrderByNode, SelectNode, SubqueryNode, WithNode, WithSelectNode
from data_structures.column import Column
from data_structures.table import Table

from ..types import Generated, GenerationRequest
from .utils import has_ordering, rand_range


class SelectGenerator:
    """Generate a SELECT AST using configurable modules."""

    def __init__(
        self,
        from_generator,
        projection_generator,
        bool_expr_generator,
        order_by_generator,
        limit_generator,
    ):
        self.from_generator = from_generator
        self.projection_generator = projection_generator
        self.bool_expr_generator = bool_expr_generator
        self.order_by_generator = order_by_generator
        self.limit_generator = limit_generator
        self.set_operation_generator = None

    def generate(self, ctx, request: GenerationRequest | None = None) -> Generated:
        request = request or GenerationRequest()
        ctx.scope_resolver.push_scope(allow_outer_refs=bool(request.options.get("allow_outer_refs", False)))
        previous_cte_tables = ctx.flags.get("cte_tables")
        try:
            with_node = self._maybe_generate_ctes(ctx, request)
            select_node = SelectNode()
            select_node.tables = ctx.tables
            select_node.functions = ctx.functions
            distinct_probability = request.options.get("distinct_probability")
            select_node.distinct = (
                ctx.should("select.distinct_prob", 0.0)
                if distinct_probability is None
                else ctx.rng.random() < float(distinct_probability)
            )

            from_generated = self.from_generator.generate(
                ctx,
                GenerationRequest(
                    {"config_prefix": request.options.get("from_config_prefix")}
                ),
            )
            select_node.set_from_clause(from_generated.node)

            alias_prefix = self._next_projection_alias_prefix(ctx)
            projection_generated = self.projection_generator.generate(
                ctx,
                GenerationRequest(
                    {
                        "count": request.options.get("projection_count"),
                        "categories": request.options.get("projection_categories"),
                        "data_types": request.options.get("projection_data_types"),
                        "allow_literal_fallback": request.options.get("for_set_operation", False),
                        "alias_prefix": alias_prefix,
                        "expr_kind_weights": request.options.get("projection_expr_kind_weights"),
                        "strict_expr_kind": request.options.get(
                            "projection_strict_expr_kind", False
                        ),
                    }
                ),
            )
            for expr, alias in projection_generated.node:
                select_node.add_select_expression(expr, alias)

            if self._should_clause(ctx, request, "where", "select.where.enabled_prob", 0.0):
                where_options = dict(request.options.get("where_options") or {})
                where_options.setdefault("clause", "where")
                where_generated = self.bool_expr_generator.generate(
                    ctx, GenerationRequest(where_options)
                )
                select_node.set_where_clause(where_generated.node)

            if request.options.get("correlate_subquery"):
                self.bool_expr_generator.add_subquery_correlation(
                    ctx, select_node, request.options.get("correlation_probability"),
                )

            having_node = None
            if self._should_clause(ctx, request, "having", "select.having.enabled_prob", 0.0):
                having_generated = self.bool_expr_generator.generate(
                    ctx,
                    GenerationRequest(
                        {
                            "clause": "having",
                            "select_node": select_node,
                            "max_depth": ctx.spec.get("having_bool.max_depth", 2),
                        }
                    ),
                )
                having_node = having_generated.node

            has_aggregate = self._apply_grouping_dependencies(ctx, select_node, having_node)
            if (select_node.group_by_clause and having_node is None
                    and ctx.dialect.supports_generation_syntax("group_by_all")
                    and not any(self._contains_window(expr) for expr, _ in select_node.select_expressions)
                    and ctx.should("select.group_by.all_prob", 0.0)):
                select_node.set_group_by_clause(GroupByNode(all_columns=True))
            if having_node and (has_aggregate or select_node.group_by_clause):
                select_node.set_having_clause(having_node)

            is_grouped = has_aggregate or bool(select_node.group_by_clause)

            wants_order_by = self._should_clause(ctx, request, "order_by", "select.order_by.enabled_prob", 0.0)
            wants_limit = self._should_clause(ctx, request, "limit", "select.limit.enabled_prob", 0.0)
            if wants_order_by or wants_limit:
                order_by_node = self._generate_order_by(ctx, select_node, is_grouped)
                if has_ordering(order_by_node):
                    if (ctx.dialect.supports_generation_syntax("order_by_all")
                            and ctx.should("select.order_by.all_prob", 0.0)):
                        order_by_node = OrderByNode(all_columns=True)
                    select_node.set_order_by_clause(order_by_node)

            if wants_limit and has_ordering(select_node.order_by_clause):
                limit_generated = self.limit_generator.generate(ctx)
                select_node.set_limit_clause(limit_generated.node)
                if ctx.dialect.supports_generation_syntax("offset_fetch"):
                    if ctx.should("select.limit.offset_prob", 0.0):
                        offset_range = ctx.spec.get("select.limit.offset_range", [0, 3])
                        select_node.offset = LiteralNode(rand_range(ctx.rng, offset_range, 0, 3), "INT")
                        select_node.meta["offset_rows"] = True
                    if ctx.should("select.limit.fetch_prob", 0.0):
                        select_node.meta["fetch_kind"] = "NEXT"

            if hasattr(select_node, "validate_all_columns"):
                valid, _ = select_node.validate_all_columns()
                if not valid and hasattr(select_node, "repair_invalid_columns"):
                    select_node.repair_invalid_columns()

            node = WithSelectNode(with_node, select_node) if with_node else select_node
            return Generated(node=node, output_columns=projection_generated.output_columns)
        finally:
            if previous_cte_tables is None:
                ctx.flags.pop("cte_tables", None)
            else:
                ctx.flags["cte_tables"] = previous_cte_tables
            ctx.scope_resolver.pop_scope()

    def _maybe_generate_ctes(self, ctx, request: GenerationRequest):
        if ctx.dialect is not None and not ctx.dialect.supports_cte():
            return None
        allow_cte = request.options.get(
            "allow_cte",
            ctx.depth == 0
            and not request.options.get("as_subquery")
            and not request.options.get("for_set_operation"),
        )
        if not allow_cte or not ctx.should("select.cte.enabled_prob", 0.0):
            return None

        cte_count = rand_range(ctx.rng, ctx.spec.get("select.cte.count", [1, 1]), 1, 1)
        projection_count_cfg = ctx.spec.get("select.cte.projection_count", [1, 3])
        with_node = WithNode()
        cte_tables = list(ctx.flags.get("cte_tables", []))

        for _ in range(cte_count):
            cte_name = self._next_cte_name(ctx)
            projection_count = rand_range(ctx.rng, projection_count_cfg, 1, 3)
            child_ctx = ctx.fork(depth=ctx.depth + 1)
            previous_disable_nested_limit = ctx.flags.get("monetdb_disable_nested_limit")
            if self._is_monetdb(ctx):
                ctx.flags["monetdb_disable_nested_limit"] = True
            try:
                options = {
                    "allow_cte": False,
                    "as_subquery": True,
                    "projection_count": projection_count,
                    "clause_probabilities": {
                        "where": ctx.spec.get("select.cte.where.enabled_prob", ctx.spec.get("select.where.enabled_prob", 0.0)),
                        "having": ctx.spec.get("select.cte.having.enabled_prob", ctx.spec.get("select.having.enabled_prob", 0.0)),
                        "order_by": ctx.spec.get("select.cte.order_by.enabled_prob", ctx.spec.get("select.order_by.enabled_prob", 0.0)),
                        "limit": 0.0 if self._is_monetdb(ctx) else ctx.spec.get("select.cte.limit.enabled_prob", ctx.spec.get("select.limit.enabled_prob", 0.0)),
                    },
                }
                generator = self
                if (
                    self.set_operation_generator is not None
                    and ctx.should("select.cte.set_operation.enabled_prob", 0.0)
                ):
                    generator = self.set_operation_generator
                generated = generator.generate(child_ctx, GenerationRequest(options))
            finally:
                if previous_disable_nested_limit is None:
                    ctx.flags.pop("monetdb_disable_nested_limit", None)
                else:
                    ctx.flags["monetdb_disable_nested_limit"] = previous_disable_nested_limit
            cte_select = generated.node
            columns = [
                Column(
                    name=col.name,
                    data_type=col.data_type,
                    category=col.category,
                    is_nullable=col.nullable,
                    table_name=cte_name,
                )
                for col in generated.output_columns
            ]
            if not columns:
                columns = [Column("col_1", "INT", "numeric", True, cte_name)]
            cte_table = Table(
                name=cte_name,
                columns=columns,
                primary_key=columns[0].name,
                foreign_keys=[],
            )
            with_node.add_cte(cte_name, cte_select, len(columns))
            cte_tables.append(cte_table)

        ctx.flags["cte_tables"] = cte_tables
        return with_node

    def _next_cte_name(self, ctx) -> str:
        counter = int(ctx.flags.get("cte_counter", 0)) + 1
        ctx.flags["cte_counter"] = counter
        return f"cte_{counter}"

    def _next_projection_alias_prefix(self, ctx) -> str:
        counter = int(ctx.flags.get("query_block_counter", 0)) + 1
        ctx.flags["query_block_counter"] = counter
        return f"q{counter}"

    def _should_clause(self, ctx, request: GenerationRequest, name: str, path: str, default_prob: float) -> bool:
        if name == "limit" and ctx.flags.get("monetdb_disable_nested_limit"):
            return False
        clause_probabilities = request.options.get("clause_probabilities") or {}
        if name in clause_probabilities:
            return ctx.rng.random() < float(clause_probabilities[name])
        return ctx.should(path, default_prob)

    def _is_monetdb(self, ctx) -> bool:
        return str(getattr(getattr(ctx, "dialect", None), "name", "")).upper() == "MONETDB"

    def _generate_order_by(self, ctx, select_node: SelectNode, is_grouped: bool):
        if is_grouped or select_node.distinct:
            return self._order_by_select_expressions(ctx, select_node)
        generated = self.order_by_generator.generate(ctx)
        return generated.node

    def _order_by_select_expressions(self, ctx, select_node: SelectNode):
        candidates = [
            (expr, alias)
            for expr, alias in select_node.select_expressions
            if alias and self._is_orderable_expr(expr) and self._is_expr_visible_in_select_scope(select_node, expr)
        ]
        if not candidates:
            return None

        max_columns = int(ctx.spec.get("select.order_by.max_columns", 2) or 1)
        count = min(ctx.rng.randint(1, max(1, max_columns)), len(candidates))
        selected = ctx.rng.sample(candidates, count)
        order_by = OrderByNode()
        for expr, alias in selected:
            metadata = getattr(expr, "metadata", {}) or {}
            order_by.add_expression(
                AliasReferenceNode(
                    alias,
                    metadata.get("return_type") or metadata.get("data_type", "unknown"),
                    metadata.get("category", "any"),
                ),
                ctx.rng.choice(["ASC", "DESC"]),
            )
        return order_by

    def _is_orderable_expr(self, expr) -> bool:
        if isinstance(expr, SubqueryNode):
            return False
        category = self._expr_category(expr)
        return category in {"numeric", "string", "datetime", "boolean", "any"}

    def _is_expr_visible_in_select_scope(self, select_node, expr) -> bool:
        from_clause = getattr(select_node, "from_clause", None)
        if not from_clause or not hasattr(expr, "collect_table_aliases"):
            return True
        if not expr.collect_table_aliases().issubset(from_clause.get_all_aliases()):
            return False
        if hasattr(expr, "validate_columns"):
            valid, _ = expr.validate_columns(from_clause)
            return valid
        return True

    def _expr_category(self, expr) -> str:
        metadata = getattr(expr, "metadata", {}) or {}
        category = metadata.get("category")
        if category:
            return category
        data_type = self._expr_data_type(expr).lower()
        if data_type in {"int", "integer", "bigint", "smallint", "tinyint", "float", "double", "decimal", "numeric"}:
            return "numeric"
        if data_type in {"string", "varchar", "char", "text"}:
            return "string"
        if data_type in {"date", "datetime", "timestamp", "time"}:
            return "datetime"
        if data_type in {"bool", "boolean"}:
            return "boolean"
        return "any"

    def _expr_data_type(self, expr) -> str:
        metadata = getattr(expr, "metadata", {}) or {}
        return metadata.get("return_type") or metadata.get("data_type") or getattr(expr, "data_type", "unknown")

    def _apply_grouping_dependencies(self, ctx, select_node: SelectNode, having_node=None) -> bool:
        """Build GROUP BY from non-aggregate dependencies in SELECT and HAVING."""

        expressions = [expr for expr, _ in select_node.select_expressions]
        if having_node is not None:
            expressions.append(having_node)
        has_aggregate = any(self._contains_outer_aggregate(expr) for expr in expressions)
        if not has_aggregate and having_node is None:
            return False

        group_by = GroupByNode()
        seen_sql = set()
        for expr in expressions:
            for dependency in self._collect_grouping_dependencies(expr):
                expr_sql = ctx.dialect.render(dependency)
                if expr_sql in seen_sql:
                    continue
                seen_sql.add(expr_sql)
                group_by.add_expression(dependency.copy() if hasattr(dependency, "copy") else dependency)

        if group_by.expressions:
            select_node.set_group_by_clause(group_by)
        return has_aggregate

    def _contains_outer_aggregate(self, expr) -> bool:
        if isinstance(expr, SubqueryNode):
            return False
        if (
            isinstance(expr, FunctionCallNode)
            and getattr(getattr(expr, "function", None), "func_type", "") == "aggregate"
        ):
            return True
        return any(self._contains_outer_aggregate(child) for child in getattr(expr, "children", []) or [])

    def _contains_window(self, expr) -> bool:
        if isinstance(expr, SubqueryNode):
            return False
        if isinstance(expr, FunctionCallNode) and getattr(getattr(expr, "function", None), "func_type", "") == "window":
            return True
        return any(self._contains_window(child) for child in getattr(expr, "children", []) or [])

    def _collect_grouping_dependencies(self, expr):
        if isinstance(expr, SubqueryNode):
            return expr.get_direct_correlated_outer_references()
        if isinstance(expr, ColumnReferenceNode):
            return [expr]
        if isinstance(expr, FunctionCallNode):
            function_type = getattr(getattr(expr, "function", None), "func_type", "")
            if function_type == "aggregate":
                return []
            if function_type == "window":
                return list((getattr(expr, "metadata", {}) or {}).get("dependency_columns", []))
        dependencies = []
        for child in getattr(expr, "children", []) or []:
            dependencies.extend(self._collect_grouping_dependencies(child))
        return dependencies
