"""Value expression generation for configurable SQL."""

from collections.abc import Mapping

from ast_nodes import AliasReferenceNode, ArithmeticNode, ColumnReferenceNode, FromNode, FunctionCallNode, LimitNode, LiteralNode, OrderByNode, SelectNode, SubqueryNode
from data_structures.function import Function

from ..resolvers.scope_resolver import column_symbol_to_column
from ..types import ColumnRequest, Generated, GenerationRequest
from ..type_groups import NUMERIC_BINARY, numeric_binary_member
from .utils import has_ordering, literal_for_category, next_alias, weighted_choice


class ValueExprGenerator:
    """Generate scalar value expressions."""

    COMPARISON_EXPR_KINDS = ("column", "literal", "function", "arithmetic", "subquery")

    def __init__(
        self,
        from_generator=None,
        bool_expr_generator=None,
        window_function_generator=None,
        select_generator=None,
    ):
        self.from_generator = from_generator
        self.bool_expr_generator = bool_expr_generator
        self.window_function_generator = window_function_generator
        self.select_generator = select_generator

    def generate(self, ctx, request: GenerationRequest | None = None) -> Generated:
        request = request or GenerationRequest()
        expected_category = request.options.get("expected_category")
        expected_data_type = request.options.get("expected_data_type")
        allowed_kinds = request.options.get("allowed_kinds")
        strict_expr_kind = bool(request.options.get("strict_expr_kind", False))

        configured_weights = request.options.get("expr_kind_weights")
        if configured_weights is None:
            configured_weights = ctx.spec.get("select.projection.expr_kinds", {"column": 1.0})
        weights = self._expr_kind_weights(configured_weights)
        if allowed_kinds:
            weights = {key: value for key, value in weights.items() if key in allowed_kinds}
        kind = weighted_choice(ctx.rng, weights, "column")

        if kind == "column":
            required_data_type = self._required_data_type(expected_category, expected_data_type)
            try:
                return self._column(
                    ctx,
                    expected_category,
                    request.options.get("clause", "select"),
                    required_data_type,
                )
            except ValueError:
                if strict_expr_kind:
                    raise
        if kind == "literal":
            if request.options.get("cast_literal"):
                return self._typed_literal(ctx, expected_category, expected_data_type)
            return self._literal(ctx, expected_category, expected_data_type)
        if kind == "bool_expr":
            generated = self._bool_expr(ctx)
            if self._matches_expected(generated, expected_category, expected_data_type):
                return generated
        if kind == "subquery":
            generated = self._scalar_subquery(ctx, expected_category, expected_data_type)
            if self._matches_expected(generated, expected_category, expected_data_type):
                return generated
        if kind == "function":
            generated = self._function(
                ctx,
                expected_category,
                expected_data_type=expected_data_type,
                clause=request.options.get("clause", "select"),
            )
            if self._matches_expected(generated, expected_category, expected_data_type):
                return generated
        if kind == "window_function" and self.window_function_generator:
            generated = self.window_function_generator.generate(ctx, request)
            if self._matches_expected(generated, expected_category, expected_data_type):
                return generated
        if kind == "arithmetic":
            generated = self._arithmetic(ctx)
            if self._matches_expected(generated, expected_category, expected_data_type):
                return generated
        if expected_category == "boolean" and not strict_expr_kind:
            generated = self._bool_expr(ctx)
            if self._matches_expected(generated, expected_category, expected_data_type):
                return generated
        if strict_expr_kind:
            raise ValueError(
                f"Unable to generate {kind} expression"
                + (f" for category={expected_category}" if expected_category else "")
            )
        required_data_type = self._required_data_type(expected_category, expected_data_type)
        return self._column(
            ctx,
            expected_category,
            request.options.get("clause", "select"),
            required_data_type,
        )

    def generate_comparable(
        self,
        ctx,
        expected_category=None,
        expected_data_type=None,
        clause="where",
        allowed_kinds=None,
    ) -> Generated:
        """Randomly generate one scalar operand suitable for a binary predicate."""

        allowed = set(allowed_kinds or self.COMPARISON_EXPR_KINDS)
        kinds = [kind for kind in self.COMPARISON_EXPR_KINDS if kind in allowed]
        ctx.rng.shuffle(kinds)
        for kind in kinds:
            try:
                generated = self.generate(
                    ctx,
                    GenerationRequest(
                        {
                            "clause": clause,
                            "expected_category": expected_category,
                            "expected_data_type": expected_data_type,
                            "expr_kind_weights": {kind: 1.0},
                            "strict_expr_kind": True,
                        }
                    ),
                )
            except ValueError:
                continue
            if generated.type_category and generated.type_category != "any":
                return generated
        detail = f" for category={expected_category}" if expected_category else ""
        raise ValueError(f"No comparable scalar expression available{detail}")

    def _column(self, ctx, expected_category=None, clause="select", expected_data_type=None) -> Generated:
        symbol = ctx.dependency_resolver.choose_column(
            ctx,
            ColumnRequest(
                category=expected_category,
                data_type=expected_data_type,
                clause=clause,
                orderable_only=clause == "order_by",
            ),
        )
        node = ColumnReferenceNode(column_symbol_to_column(symbol), symbol.table_alias)
        return Generated(
            node=node,
            type_category=symbol.category,
            data_type=symbol.data_type,
            referenced_columns={symbol.qualified_name},
        )

    def _literal(self, ctx, expected_category=None, expected_data_type=None) -> Generated:
        category = expected_category or ctx.rng.choice(["numeric", "string", "datetime", "boolean"])
        if category == NUMERIC_BINARY:
            # A numeric literal is a valid member even when the first branch
            # supplies BIT/BLOB. Keep its real type rather than borrowing it.
            category, expected_data_type = "numeric", "INT"
        if category not in {"numeric", "string", "datetime", "time", "boolean"}:
            value, data_type = None, expected_data_type or "UNKNOWN"
        else:
            value, data_type = literal_for_category(ctx.rng, category, expected_data_type)
        node = LiteralNode(value, data_type)
        node.metadata["category"] = category
        return Generated(node=node, type_category=category, data_type=data_type)

    def _typed_literal(self, ctx, expected_category=None, expected_data_type=None) -> Generated:
        generated = self._literal(ctx, expected_category, expected_data_type)
        cast_type = self._set_operation_cast_type(
            ctx,
            generated.type_category,
            generated.data_type,
        )
        cast_function = Function(
            "CAST",
            2,
            2,
            ["any", "string"],
            generated.data_type or cast_type,
            "scalar",
        )
        node = FunctionCallNode(cast_function)
        node.add_child(generated.node)
        node.add_child(LiteralNode(cast_type, "STRING"))
        node.metadata["return_type"] = generated.data_type or cast_type
        node.metadata["data_type"] = generated.data_type or cast_type
        node.metadata["category"] = generated.type_category
        return Generated(
            node=node,
            type_category=generated.type_category,
            data_type=generated.data_type or cast_type,
        )

    def _set_operation_cast_type(self, ctx, category, data_type) -> str:
        dialect = str(getattr(getattr(ctx, "dialect", None), "name", "")).upper()
        normalized = str(data_type or "").upper().strip()
        base = self._base_type(normalized)
        if category == "numeric":
            return "NUMERIC"
        if category == "string":
            return "TEXT" if dialect in {"POSTGRESQL", "CRATEDB"} else "VARCHAR"
        if category == "boolean":
            return "BOOLEAN"
        if category == "datetime":
            if base == "DATE":
                return "DATE"
            return "TIMESTAMP" if dialect in {"POSTGRESQL", "CRATEDB"} else "DATETIME"
        if category == "time":
            return "TEXT" if dialect == "CRATEDB" else "TIME"
        if category == "json":
            if dialect == "CRATEDB":
                return "TEXT"
            return "JSONB" if dialect == "POSTGRESQL" else "JSON"
        if category == "binary":
            if dialect == "CRATEDB":
                return "INTEGER" if base == "BIT" else "TEXT"
            if base == "BIT":
                return normalized
            return "BYTEA" if dialect == "POSTGRESQL" else "BINARY"
        if category == "interval":
            return "INTERVAL"
        return normalized if normalized not in {"", "ANY", "UNKNOWN"} else "TEXT"

    def _expr_kind_weights(self, configured) -> dict[str, float]:
        if isinstance(configured, Mapping):
            return {str(kind): float(weight) for kind, weight in configured.items()}
        if isinstance(configured, str):
            return {configured: 1.0}
        if isinstance(configured, (list, tuple)):
            return {str(kind): 1.0 for kind in configured}
        return {"column": 1.0}

    def _arithmetic(self, ctx, depth: int = 0) -> Generated | None:
        try:
            left = self._arithmetic_operand(ctx, "left", depth)
            right = self._arithmetic_operand(ctx, "right", depth)
        except Exception:
            return None

        node = ArithmeticNode(ctx.rng.choice(ctx.spec.get("arithmetic.operators", ["+", "-", "*", "/", "%"])))
        node.add_child(left.node)
        node.add_child(right.node)
        node.metadata["category"] = "numeric"
        node.metadata["data_type"] = "numeric"
        return Generated(
            node=node,
            type_category="numeric",
            data_type="numeric",
            referenced_columns=set(left.referenced_columns) | set(right.referenced_columns),
        )

    def _arithmetic_operand(self, ctx, side: str, depth: int) -> Generated:
        max_depth = int(ctx.spec.get("arithmetic.max_depth", 1) or 1)
        default_spec = {"kind": "column"} if side == "left" else {"column": 0.5, "literal": 0.5}
        spec = ctx.spec.get(f"arithmetic.operands.{side}", default_spec)
        kind = self._arithmetic_operand_kind(ctx, spec)
        if kind == "arithmetic" and depth < max_depth:
            generated = self._arithmetic(ctx, depth + 1)
            if generated:
                return generated
        if kind == "literal":
            return self._numeric_literal(ctx)
        return self._column(ctx, "numeric")

    def _arithmetic_operand_kind(self, ctx, spec) -> str:
        if isinstance(spec, str):
            return spec
        if isinstance(spec, dict):
            if "kind" in spec:
                return str(spec.get("kind") or "column")
            return weighted_choice(ctx.rng, spec, "column")
        if isinstance(spec, (list, tuple)) and spec:
            return str(ctx.rng.choice(list(spec)))
        return "column"

    def _numeric_literal(self, ctx) -> Generated:
        value = ctx.rng.randint(1, 100)
        node = LiteralNode(value, "INT")
        node.metadata["category"] = "numeric"
        return Generated(node=node, type_category="numeric", data_type="INT")

    def _bool_expr(self, ctx) -> Generated | None:
        if not self.bool_expr_generator:
            return None
        generated = self.bool_expr_generator.generate(
            ctx,
            GenerationRequest(
                {
                    "clause": "select",
                    "max_depth": ctx.spec.get("select.projection.bool_expr.max_depth", ctx.spec.get("bool_expr.max_depth", 2)),
                }
            ),
        )
        return Generated(
            node=generated.node,
            type_category="boolean",
            data_type="BOOLEAN",
            used_aggregate=generated.used_aggregate,
            used_window=generated.used_window,
            referenced_columns=generated.referenced_columns,
        )

    def _scalar_subquery(self, ctx, expected_category=None, expected_data_type=None) -> Generated | None:
        if ctx.depth >= int(ctx.spec.get("subquery.max_depth", ctx.max_depth) or ctx.max_depth):
            return None
        if not ctx.tables:
            return None

        child_ctx = ctx.fork(depth=ctx.depth + 1)
        scalar_scope = child_ctx.scope_resolver.push_scope()
        try:
            if self.from_generator:
                from_node = self.from_generator.generate(child_ctx).node
            else:
                table = child_ctx.rng.choice(child_ctx.tables)
                alias = next_alias(child_ctx)
                from_node = FromNode()
                from_node.add_table(table, alias)
                child_ctx.scope_resolver.register_table(table, alias)

            select_node = SelectNode()
            select_node.tables = child_ctx.tables
            select_node.functions = child_ctx.functions
            select_node.set_from_clause(from_node)
            projection = self._scalar_subquery_projection(
                child_ctx,
                expected_category,
                expected_data_type,
            )
            projection_alias = "subq_col_1"
            select_node.add_select_expression(projection.node, projection_alias)
            if projection.used_aggregate:
                select_node.metadata["scalar_subquery_has_aggregate"] = True
            if self.bool_expr_generator and child_ctx.rng.random() < float(
                child_ctx.spec.get("subquery.scalar_subquery.where.enabled_prob", 0.0)
            ):
                correlated = child_ctx.rng.random() < float(
                    child_ctx.spec.get("subquery.correlated_prob", 0.0)
                )
                if correlated:
                    scalar_scope.allow_outer_refs = True
                    try:
                        where_generated = self.bool_expr_generator.generate_correlated(child_ctx)
                    except ValueError:
                        where_generated = None
                else:
                    where_generated = None
                if where_generated is None:
                    where_generated = self.bool_expr_generator.generate(
                        child_ctx,
                        GenerationRequest(
                            {
                                "clause": "where",
                                "max_depth": child_ctx.spec.get("subquery.scalar_subquery.where.max_depth", 1),
                            }
                        ),
                    )
                select_node.set_where_clause(where_generated.node)
            if self.select_generator:
                self.select_generator._apply_grouping_dependencies(child_ctx, select_node)
            order_by = self._scalar_subquery_order_by(child_ctx, projection, projection_alias)
            if not has_ordering(order_by):
                # A scalar subquery needs its one-row cap. Reject the
                # candidate so expression generation can choose a fallback.
                return None
            select_node.set_order_by_clause(order_by)
            select_node.set_limit_clause(LimitNode(1))
            subquery_node = SubqueryNode(select_node, "")
            outer_references = subquery_node.get_direct_correlated_outer_references()
            return Generated(
                node=subquery_node,
                type_category=projection.type_category,
                data_type=projection.data_type,
                referenced_columns={
                    (
                        f"{reference.table_alias}.{reference.column.name}"
                        if reference.table_alias
                        else reference.column.name
                    )
                    for reference in outer_references
                },
            )
        finally:
            child_ctx.scope_resolver.pop_scope()

    def _scalar_subquery_projection(self, ctx, expected_category=None, expected_data_type=None) -> Generated:
        configured_kinds = ctx.spec.get(
            "subquery.scalar_subquery.projection.expr_kinds",
            ["column", "function", "arithmetic", "literal"],
        )
        weights = self._expr_kind_weights(configured_kinds)
        if expected_category == "boolean" and "bool_expr" not in weights:
            weights["bool_expr"] = 1.0
        try:
            return self.generate(
                ctx,
                GenerationRequest(
                    {
                        "expected_category": expected_category,
                        "expected_data_type": expected_data_type,
                        "expr_kind_weights": weights,
                        "cast_literal": True,
                        "clause": "select",
                    }
                ),
            )
        except ValueError:
            if "literal" in weights:
                return self._typed_literal(ctx, expected_category, expected_data_type)
            raise

    def _scalar_subquery_order_by(self, ctx, projection: Generated, alias: str):
        order_by = OrderByNode()
        order_by.add_expression(
            AliasReferenceNode(
                alias,
                projection.data_type or "unknown",
                projection.type_category or "any",
            ),
            ctx.rng.choice(["ASC", "DESC"]),
        )
        return order_by

    def generate_aggregate(self, ctx, expected_category=None, clause="having") -> Generated | None:
        """Generate an aggregate over columns visible in the current query scope."""

        return self._function(
            ctx,
            expected_category,
            forced_function_type="aggregate",
            clause=clause,
        )

    def _function(
        self,
        ctx,
        expected_category=None,
        expected_data_type=None,
        forced_function_type=None,
        clause="select",
    ) -> Generated | None:
        if forced_function_type:
            allowed_function_types = {forced_function_type}
        elif clause in {"where", "join_on", "having"}:
            allowed_function_types = {"scalar"}
        else:
            allowed_function_types = {"scalar", "aggregate"}
        functions = [
            func
            for func in ctx.functions
            if getattr(func, "func_type", "") in allowed_function_types
            and getattr(func, "max_params", 0) is not None
            and getattr(func, "max_params", 0) <= 2
            and not getattr(func, "name", "").upper().startswith("JSON_")
            and not self._is_spatial_function(func)
            and getattr(func, "name", "").upper() not in {
                "POWER", "EXP", "BIT_AND", "BIT_OR", "BIT_XOR",
            }
            and ctx.dialect.functions.is_supported(getattr(func, "name", ""))
        ]
        function_type_weights = ctx.spec.get("select.projection.function_types", None)
        if function_type_weights and not forced_function_type:
            preferred_type = weighted_choice(ctx.rng, function_type_weights, "scalar")
            preferred_functions = [
                func for func in functions
                if getattr(func, "func_type", "") == preferred_type
            ]
            if preferred_functions:
                functions = preferred_functions
        if expected_category:
            functions = [
                func for func in functions
                if (
                    self._category_from_type(getattr(func, "return_type", "")) == expected_category
                    or self._returns_first_argument_type(func)
                )
            ]
        if not functions:
            return None

        for _ in range(5):
            func = ctx.rng.choice(functions)
            node = FunctionCallNode(func)
            param_count = ctx.rng.randint(func.min_params, func.max_params)
            ok = True
            shared_any_category = None
            first_argument = None
            referenced_columns = set()
            for idx in range(param_count):
                if func.name.upper() in {"CAST", "CONVERT"} and idx == 1:
                    node.add_child(LiteralNode(
                        self._conversion_target(ctx, first_argument),
                        "STRING",
                    ))
                    continue
                param_type = func.param_types[min(idx, len(func.param_types) - 1)] if func.param_types else "any"
                category = self._category_from_type(param_type)
                if category == "any":
                    category = shared_any_category or expected_category
                    if category is None:
                        category = ctx.rng.choice(["numeric", "string", "datetime", "boolean"])
                    shared_any_category = category
                try:
                    argument_data_type = None
                    if self._returns_first_argument_type(func):
                        argument_data_type = self._required_data_type(category, expected_data_type)
                    generated_arg = self._column(
                        ctx,
                        category,
                        clause,
                        argument_data_type,
                    )
                except ValueError:
                    ok = False
                    break
                if not node.add_child(generated_arg.node):
                    ok = False
                    break
                if first_argument is None:
                    first_argument = generated_arg
                referenced_columns.update(generated_arg.referenced_columns)
            if ok:
                return_type = getattr(func, "return_type", "unknown")
                return_category = self._category_from_type(return_type)
                if self._returns_first_argument_type(func) and first_argument is not None:
                    return_type = first_argument.data_type or return_type
                    return_category = first_argument.type_category or self._category_from_type(return_type)
                return_type, return_category = self._dialect_return_type(
                    ctx,
                    func,
                    node,
                    return_type,
                    return_category,
                )
                node.metadata["return_type"] = return_type
                node.metadata["data_type"] = return_type
                node.metadata["category"] = return_category
                return Generated(
                    node=node,
                    type_category=return_category,
                    data_type=return_type,
                    used_aggregate=getattr(func, "func_type", "") == "aggregate",
                    referenced_columns=referenced_columns,
                )
        return None

    def _conversion_target(self, ctx, source: Generated | None) -> str:
        category = source.type_category if source else "any"
        targets = {
            "numeric": ["SIGNED", "DECIMAL(10,2)"],
            "string": ["CHAR"],
            "datetime": ["DATE", "DATETIME"],
            "boolean": ["CHAR"],
        }
        return ctx.rng.choice(targets.get(category, ["CHAR"]))

    def _returns_first_argument_type(self, func) -> bool:
        return getattr(func, "name", "").upper() in {"MAX", "MIN", "IFNULL", "NULLIF"}

    def _dialect_return_type(self, ctx, func, node, return_type, return_category):
        name = getattr(func, "name", "").upper()
        dialect = str(getattr(getattr(ctx, "dialect", None), "name", "")).upper()
        if name == "TIMEDIFF":
            if dialect == "POSTGRESQL":
                return "INTERVAL", "interval"
            if dialect in {"SQLITE", "DUCKDB"}:
                return "INT", "numeric"
        if name in {"CAST", "CONVERT"} and len(node.children) >= 2:
            target = str(getattr(node.children[1], "value", "") or "").upper()
            target = {
                "SIGNED": "BIGINT",
                "CHAR": "VARCHAR",
                "DATETIME": "TIMESTAMP" if dialect == "POSTGRESQL" else "DATETIME",
            }.get(target, target)
            if target:
                return target, self._category_from_type(target)
        return return_type, return_category

    def _matches_expected(self, generated, expected_category=None, expected_data_type=None) -> bool:
        if generated is None:
            return False
        if expected_category is None:
            return True
        if expected_category == NUMERIC_BINARY:
            return numeric_binary_member(generated.type_category, generated.data_type)
        if generated.type_category != expected_category:
            return False
        required_data_type = self._required_data_type(expected_category, expected_data_type)
        if not required_data_type:
            return True
        return self._base_type(generated.data_type) == self._base_type(required_data_type)

    def _required_data_type(self, category, data_type):
        if not data_type or category not in {"any", "binary", "json", "time"}:
            return None
        return data_type

    def _base_type(self, data_type) -> str:
        return str(data_type or "").split("(", 1)[0].strip().upper()

    def _category_from_type(self, data_type: str) -> str:
        normalized = (data_type or "").lower()
        if normalized in {"int", "integer", "bigint", "smallint", "tinyint", "float", "double", "decimal", "numeric"}:
            return "numeric"
        if normalized in {"string", "varchar", "char", "text"}:
            return "string"
        if normalized in {"date", "datetime", "timestamp"}:
            return "datetime"
        if normalized == "time":
            return "time"
        if normalized == "interval":
            return "interval"
        if normalized in {"bool", "boolean"}:
            return "boolean"
        return "any"

    def _is_spatial_function(self, func) -> bool:
        name = getattr(func, "name", "").upper()
        return (
            name == "POINT"
            or name.startswith("ST_")
            or "GEOM" in name
            or "GEOMETRY" in name
            or "LINESTRING" in name
            or "POLYGON" in name
            or "WKB" in name
            or "WKT" in name
            or "GEOHASH" in name
        )
