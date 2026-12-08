"""Boolean expression generation for configurable SQL."""

from ast_nodes import ColumnReferenceNode, ComparisonNode, FromNode, FunctionCallNode, LimitNode, LiteralNode, LogicalNode, OrderByNode, SelectNode, SubqueryNode

from ..types import ColumnRequest, Generated, GenerationRequest
from .utils import has_ordering, literal_for_category, next_alias, weighted_choice
from ..resolvers.scope_resolver import column_symbol_to_column


class BoolExprGenerator:
    """Generate boolean expressions suitable for WHERE/HAVING."""

    NUMERIC_TYPES = {"INT", "INTEGER", "BIGINT", "SMALLINT", "TINYINT", "FLOAT", "DOUBLE", "DECIMAL", "NUMERIC", "REAL"}
    STRING_TYPES = {"VARCHAR", "CHAR", "TEXT", "LONGTEXT", "MEDIUMTEXT", "TINYTEXT", "STRING"}
    DATETIME_TYPES = {"DATE", "DATETIME", "TIMESTAMP", "TIME"}
    BOOLEAN_TYPES = {"BOOLEAN", "BOOL"}
    SUBQUERY_ATOMS = {
        "in_subquery",
        "not_in_subquery",
        "any_all_subquery",
        "exists_subquery",
        "not_exists_subquery",
    }

    def __init__(self, from_generator=None, value_expr_generator=None):
        self.from_generator = from_generator
        self.value_expr_generator = value_expr_generator
        self.set_operation_generator = None

    def generate(self, ctx, request: GenerationRequest | None = None) -> Generated:
        request = request or GenerationRequest()
        clause = request.options.get("clause", "where")
        if clause == "having":
            request.options.setdefault("_having_aggregate_signatures", set())
        depth = int(request.options.get("depth", 0))
        max_depth_key = self._config_key(clause, "max_depth")
        max_depth = int(request.options.get("max_depth", ctx.spec.get(max_depth_key, 2)))

        atom_prob = float(ctx.spec.get(self._config_key(clause, "atom_prob"), 0.65))
        if depth >= max_depth or ctx.rng.random() < atom_prob:
            return self._atom(ctx, request)

        connectors_key = self._config_key(clause, "connectors")
        connectors = ctx.spec.get(connectors_key, {"and": 0.5, "or": 0.5})
        connector = weighted_choice(ctx.rng, connectors, "and")
        child_options = dict(request.options)
        child_options.update({"depth": depth + 1, "max_depth": max_depth})
        operand_specs = self._connector_operand_specs(ctx, clause, connector)
        if connector == "not":
            node = LogicalNode("NOT")
            child = self._generate_logical_operand(
                ctx,
                child_options,
                operand_specs.get("operand") or operand_specs.get("child"),
            )
            node.add_child(child.node)
            return Generated(
                node=node,
                type_category="boolean",
                data_type="BOOLEAN",
                used_aggregate=child.used_aggregate,
                used_window=child.used_window,
                referenced_columns=set(child.referenced_columns),
            )

        node = LogicalNode(connector.upper())
        left = self._generate_logical_operand(ctx, child_options, operand_specs.get("left"))
        right = self._generate_logical_operand(ctx, child_options, operand_specs.get("right"))
        node.add_child(left.node)
        node.add_child(right.node)
        return Generated(
            node=node,
            type_category="boolean",
            data_type="BOOLEAN",
            used_aggregate=left.used_aggregate or right.used_aggregate,
            used_window=left.used_window or right.used_window,
            referenced_columns=set(left.referenced_columns) | set(right.referenced_columns),
        )

    def _atom(self, ctx, request: GenerationRequest) -> Generated:
        clause = request.options.get("clause", "where")
        atoms_key = self._config_key(clause, "atoms")
        atoms = request.options.get("atom_weights")
        if atoms is None:
            atoms = ctx.spec.get(atoms_key, {"comparison": 1.0})
        atom = request.options.get("force_atom") or weighted_choice(ctx.rng, atoms, "comparison")
        if atom in {"true", "bool_true"}:
            node = LiteralNode(True, "BOOLEAN")
            node.metadata["category"] = "boolean"
            return Generated(node=node, type_category="boolean", data_type="BOOLEAN")
        if atom in {"false", "bool_false"}:
            node = LiteralNode(False, "BOOLEAN")
            node.metadata["category"] = "boolean"
            return Generated(node=node, type_category="boolean", data_type="BOOLEAN")
        if atom in self.SUBQUERY_ATOMS and not self._supports_subquery_atom(ctx, clause):
            atom = "column_comparison" if request.options.get("left_relation") and request.options.get("right_relation") else "comparison"
        if atom == "aggregate_comparison":
            return self._having_aggregate_comparison(ctx, request)
        if atom == "group_expression_comparison":
            if request.options.get("clause") == "having":
                return self._having_group_expression_comparison(ctx, request)
            return self._comparison(ctx, request)
        if atom == "column_comparison":
            return self._column_comparison(ctx, request)
        if atom == "in_subquery":
            return self._in_subquery(ctx, request)
        if atom == "not_in_subquery":
            return self._in_subquery(ctx, request, negate=True)
        if atom == "any_all_subquery":
            return self._any_all_subquery(ctx, request)
        if atom == "exists_subquery":
            return self._exists_subquery(ctx, request)
        if atom == "not_exists_subquery":
            return self._exists_subquery(ctx, request, negate=True)
        if atom == "between":
            return self._between(ctx, request)
        if atom == "not_between":
            return self._between(ctx, request, negate=True)
        if atom == "like":
            return self._like(ctx, request)
        if atom == "not_like":
            return self._like(ctx, request, negate=True)
        if atom == "regexp":
            return self._regexp(ctx, request)
        if atom == "not_regexp":
            return self._regexp(ctx, request, negate=True)
        if atom == "is_null":
            return self._is_null(ctx, request)
        if atom == "is_not_null":
            return self._is_null(ctx, request, negate=True)
        return self._comparison(ctx, request)

    def _config_key(self, clause: str, name: str) -> str:
        if clause == "join_on":
            return f"join_on.{name}"
        if clause == "having":
            return f"having_bool.{name}"
        return f"bool_expr.{name}"

    def _supports_subquery_atom(self, ctx, clause: str) -> bool:
        dialect = getattr(ctx, "dialect", None)
        if clause == "join_on" and dialect is not None:
            return dialect.supports_subqueries_in_join_condition()
        return True

    def _connector_operand_specs(self, ctx, clause: str, connector: str) -> dict:
        specs = ctx.spec.get(self._config_key(clause, "connector_operands"), {}) or {}
        return (
            specs.get(connector)
            or specs.get(connector.lower())
            or specs.get(connector.upper())
            or {}
        )

    def _generate_logical_operand(self, ctx, child_options: dict, spec) -> Generated:
        if spec is None:
            return self.generate(ctx, GenerationRequest(child_options))
        if isinstance(spec, str):
            spec = {"kind": spec}

        kind = str(spec.get("kind", "bool_expr")).lower()
        if kind == "bool_expr":
            options = dict(child_options)
            if "max_depth" in spec:
                options["max_depth"] = spec["max_depth"]
            return self.generate(ctx, GenerationRequest(options))
        if kind in {"atom", "random_atom"}:
            options = dict(child_options)
            if spec.get("atom"):
                options["force_atom"] = spec["atom"]
            return self._atom(ctx, GenerationRequest(options))
        if kind in {"literal", "bool_literal", "boolean_literal"}:
            value = bool(spec.get("value", True))
            node = LiteralNode(value, "BOOLEAN")
            node.metadata["category"] = "boolean"
            return Generated(node=node, type_category="boolean", data_type="BOOLEAN")
        if kind in {"true", "bool_true"}:
            node = LiteralNode(True, "BOOLEAN")
            node.metadata["category"] = "boolean"
            return Generated(node=node, type_category="boolean", data_type="BOOLEAN")
        if kind in {"false", "bool_false"}:
            node = LiteralNode(False, "BOOLEAN")
            node.metadata["category"] = "boolean"
            return Generated(node=node, type_category="boolean", data_type="BOOLEAN")
        return self.generate(ctx, GenerationRequest(child_options))

    def _comparison(self, ctx, request: GenerationRequest) -> Generated:
        clause = request.options.get("clause", "where")
        if clause == "having" and not request.options.get("_allow_plain_having_comparison"):
            return self._having_scoped_comparison(ctx, request)

        if not self.value_expr_generator:
            return self._is_null(ctx, request)
        require_reference = bool(request.options.get("_require_referenced_column", False))
        comparable_kinds = request.options.get("comparison_expr_kinds")
        comparable_options = (
            {"allowed_kinds": comparable_kinds}
            if comparable_kinds is not None else {}
        )
        operands = None
        for _ in range(10 if require_reference else 1):
            try:
                left = self.value_expr_generator.generate_comparable(
                    ctx, clause=clause, **comparable_options
                )
                right = self.value_expr_generator.generate_comparable(
                    ctx,
                    expected_category=left.type_category,
                    expected_data_type=left.data_type,
                    clause=clause,
                    **comparable_options,
                )
            except ValueError:
                continue
            if not require_reference or left.referenced_columns or right.referenced_columns:
                operands = (left, right)
                break
        if operands is None:
            return self._is_null(ctx, request)
        left, right = operands

        node = ComparisonNode(ctx.rng.choice(self._comparison_operators(left.type_category)))
        node.add_child(left.node)
        node.add_child(right.node)
        return Generated(
            node=node,
            type_category="boolean",
            data_type="BOOLEAN",
            used_aggregate=left.used_aggregate or right.used_aggregate,
            used_window=left.used_window or right.used_window,
            referenced_columns=set(left.referenced_columns) | set(right.referenced_columns),
        )

    def _comparison_operators(self, category: str):
        operators = ["=", "<>"]
        if category in {"numeric", "string", "datetime", "time"}:
            operators.extend([">", "<", ">=", "<="])
        return operators

    def generate_correlated(self, ctx) -> Generated:
        inner, outer = ctx.dependency_resolver.choose_correlated_pair(ctx)
        inner_node = ColumnReferenceNode(column_symbol_to_column(inner), inner.table_alias)
        outer_node = ColumnReferenceNode(column_symbol_to_column(outer), outer.table_alias)
        outer_node.metadata["correlated_outer_reference"] = True
        operands = [inner_node, outer_node]
        if ctx.rng.random() < 0.5:
            operands.reverse()

        node = ComparisonNode(ctx.rng.choice(self._comparison_operators(inner.category)))
        node.add_child(operands[0])
        node.add_child(operands[1])
        return Generated(
            node=node,
            type_category="boolean",
            data_type="BOOLEAN",
            referenced_columns={inner.qualified_name, outer.qualified_name},
        )

    def add_subquery_correlation(self, ctx, select_node, probability=None) -> None:
        """Add a WHERE correlation to the immediate enclosing SELECT only."""
        if probability is None:
            probability = ctx.spec.get("subquery.correlated_prob", 0.0)
        if ctx.rng.random() >= float(probability):
            return
        try:
            correlated = self.generate_correlated(ctx)
        except ValueError:
            # An outer scope or a compatible pair may be unavailable.
            return
        if select_node.where_clause is None:
            select_node.set_where_clause(correlated.node)
        else:
            combined = LogicalNode("AND")
            previous = select_node.where_clause
            if previous in select_node.children:
                select_node.children.remove(previous)
            combined.add_child(previous)
            combined.add_child(correlated.node)
            select_node.set_where_clause(combined)

    def _column_comparison(self, ctx, request: GenerationRequest) -> Generated:
        left_relation = request.options.get("left_relation")
        right_relation = request.options.get("right_relation")
        if not left_relation or not right_relation:
            return self._comparison(ctx, request)

        compatible_pairs = []
        for left_col in left_relation.columns:
            for right_col in right_relation.columns:
                if self._is_type_compatible(left_col.data_type, right_col.data_type):
                    compatible_pairs.append((left_col, right_col))
        if compatible_pairs:
            left, right = ctx.rng.choice(compatible_pairs)
        else:
            return self._is_null(ctx, request)

        operators = ["=", "<>"]
        if left.category == right.category == "numeric":
            operators.extend([">", "<", ">=", "<="])
        node = ComparisonNode(ctx.rng.choice(operators))
        node.add_child(ColumnReferenceNode(column_symbol_to_column(left), left.table_alias))
        node.add_child(ColumnReferenceNode(column_symbol_to_column(right), right.table_alias))
        return Generated(
            node=node,
            type_category="boolean",
            data_type="BOOLEAN",
            referenced_columns={left.qualified_name, right.qualified_name},
        )

    def _having_aggregate_comparison(self, ctx, request: GenerationRequest, allow_fallback: bool = True) -> Generated | None:
        generated = self._independent_having_aggregate(ctx, request)
        if not generated:
            return self._having_true() if allow_fallback else None

        operand = generated.node
        category = generated.type_category or self._expr_category(operand)
        comparison_type = generated.data_type or self._comparison_data_type(operand, category)
        if category == "any":
            node = ComparisonNode(ctx.rng.choice(["IS NULL", "IS NOT NULL"]))
            node.add_child(operand)
            return Generated(
                node=node,
                type_category="boolean",
                data_type="BOOLEAN",
                used_aggregate=generated.used_aggregate,
                used_window=generated.used_window,
                referenced_columns=generated.referenced_columns,
            )

        operators = ["=", "<>", ">", "<", ">=", "<="] if category == "numeric" else ["=", "<>"]
        node = ComparisonNode(ctx.rng.choice(operators))
        node.add_child(operand)
        value, data_type = literal_for_category(ctx.rng, category, comparison_type)
        literal = LiteralNode(value, data_type)
        literal.metadata["category"] = category
        node.add_child(literal)
        return Generated(
            node=node,
            type_category="boolean",
            data_type="BOOLEAN",
            used_aggregate=generated.used_aggregate,
            used_window=generated.used_window,
            referenced_columns=generated.referenced_columns,
        )

    def _independent_having_aggregate(self, ctx, request: GenerationRequest) -> Generated | None:
        if not self.value_expr_generator:
            return None

        used_signatures = request.options.setdefault("_having_aggregate_signatures", set())
        attempts = max(12, len(getattr(ctx, "functions", []) or []) * 2)
        for _ in range(attempts):
            generated = self.value_expr_generator.generate_aggregate(ctx, clause="having")
            if not generated:
                return None
            signature = ctx.dialect.render(generated.node)
            if signature in used_signatures:
                continue
            used_signatures.add(signature)
            return generated
        return None

    def _having_scoped_comparison(self, ctx, request: GenerationRequest) -> Generated:
        aggregate_generated = self._having_aggregate_comparison(ctx, request, allow_fallback=False)
        if aggregate_generated:
            return aggregate_generated
        return self._having_true()

    def _having_true(self) -> Generated:
        node = LiteralNode(True, "BOOLEAN")
        node.metadata["category"] = "boolean"
        return Generated(node=node, type_category="boolean", data_type="BOOLEAN")

    def _having_group_expression_comparison(self, ctx, request: GenerationRequest, allow_fallback: bool = True) -> Generated | None:
        options = dict(request.options)
        options["_allow_plain_having_comparison"] = True
        options["_require_referenced_column"] = True
        return self._comparison(ctx, GenerationRequest(options))

    def _is_null(self, ctx, request: GenerationRequest, negate: bool | None = None) -> Generated:
        symbol = self._choose_column(ctx, request)
        if negate is None:
            operator = ctx.rng.choice(["IS NULL", "IS NOT NULL"])
        else:
            operator = "IS NOT NULL" if negate else "IS NULL"
        node = ComparisonNode(operator)
        node.add_child(ColumnReferenceNode(column_symbol_to_column(symbol), symbol.table_alias))
        return Generated(node=node, type_category="boolean", data_type="BOOLEAN", referenced_columns={symbol.qualified_name})

    def _in_subquery(self, ctx, request: GenerationRequest, negate: bool = False) -> Generated:
        if ctx.depth >= int(ctx.spec.get("subquery.max_depth", ctx.max_depth) or ctx.max_depth):
            return self._comparison(ctx, request)

        left = self._choose_column(ctx, request, orderable_only=True)
        subquery = self._single_column_subquery(ctx, left.category, left.data_type)
        node = ComparisonNode("NOT IN" if negate else "IN")
        node.add_child(ColumnReferenceNode(column_symbol_to_column(left), left.table_alias))
        node.add_child(SubqueryNode(subquery, ""))
        return Generated(node=node, type_category="boolean", data_type="BOOLEAN", referenced_columns={left.qualified_name})

    def _any_all_subquery(self, ctx, request: GenerationRequest) -> Generated:
        if not ctx.dialect.supports_quantified_subqueries():
            return self._in_subquery(ctx, request)
        if ctx.depth >= int(ctx.spec.get("subquery.max_depth", ctx.max_depth) or ctx.max_depth):
            return self._comparison(ctx, request)

        left = self._choose_column(ctx, request, orderable_only=True)
        subquery = self._single_column_subquery(ctx, left.category, left.data_type)
        operators = ["=", "<>"]
        if left.category == "numeric":
            operators.extend([">", "<", ">=", "<="])
        node = ComparisonNode(f"{ctx.rng.choice(operators)} {ctx.rng.choice(['ANY', 'ALL'])}")
        node.add_child(ColumnReferenceNode(column_symbol_to_column(left), left.table_alias))
        node.add_child(SubqueryNode(subquery, ""))
        return Generated(node=node, type_category="boolean", data_type="BOOLEAN", referenced_columns={left.qualified_name})

    def _exists_subquery(self, ctx, request: GenerationRequest, negate: bool = False) -> Generated:
        if ctx.depth >= int(ctx.spec.get("subquery.max_depth", ctx.max_depth) or ctx.max_depth):
            return self._comparison(ctx, request)

        subquery = self._exists_select_subquery(ctx)
        node = ComparisonNode("NOT EXISTS" if negate else "EXISTS")
        node.add_child(SubqueryNode(subquery, ""))
        return Generated(node=node, type_category="boolean", data_type="BOOLEAN")

    def _single_column_subquery(self, ctx, category: str, data_type: str | None = None):
        child_ctx = ctx.fork(depth=ctx.depth + 1)
        if self._should_generate_subquery_set_operation(ctx, "in_subquery"):
            return self.set_operation_generator.generate(
                child_ctx,
                GenerationRequest(
                    {
                        "as_subquery": True,
                        "correlate_subquery": True,
                        "allow_outer_refs": True,
                        "allow_cte": False,
                        "projection_count": 1,
                        "projection_categories": [category],
                        "projection_data_types": [data_type] if data_type else None,
                        "projection_expr_kind_weights": ctx.spec.get(
                            "subquery.in_subquery.projection.expr_kinds",
                            ["column"],
                        ),
                        "from_config_prefix": "subquery.in_subquery.from",
                        "clause_probabilities": self._subquery_clause_probabilities(
                            ctx,
                            "in_subquery",
                        ),
                    }
                ),
            ).node
        child_ctx.scope_resolver.push_scope(allow_outer_refs=True)
        try:
            if self.from_generator:
                from_node = self.from_generator.generate(
                    child_ctx,
                    GenerationRequest({"config_prefix": "subquery.in_subquery.from"}),
                ).node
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
            projection = self._subquery_projection(child_ctx, "in_subquery", category)
            select_node.add_select_expression(projection.node, "subq_col_1")
            if child_ctx.rng.random() < float(child_ctx.spec.get("subquery.in_subquery.where.enabled_prob", 0.0)):
                where_generated = self.generate(
                    child_ctx,
                    GenerationRequest(
                        {
                            "clause": "where",
                            "max_depth": child_ctx.spec.get("subquery.in_subquery.where.max_depth", 1),
                        }
                    ),
                )
                select_node.set_where_clause(where_generated.node)
            self.add_subquery_correlation(child_ctx, select_node)
            self._apply_subquery_grouping(child_ctx, select_node)
            wants_order_by = child_ctx.rng.random() < float(
                child_ctx.spec.get("subquery.in_subquery.order_by.enabled_prob", 0.0)
            )
            wants_limit = (
                not self._disable_nested_limit(child_ctx)
                and child_ctx.rng.random() < float(child_ctx.spec.get("subquery.in_subquery.limit.enabled_prob", 0.0))
            )
            if not projection.used_aggregate and (wants_order_by or wants_limit):
                order_by = self._subquery_order_by(child_ctx)
                if has_ordering(order_by):
                    select_node.set_order_by_clause(order_by)
            if wants_limit and has_ordering(select_node.order_by_clause):
                limit_range = child_ctx.spec.get("subquery.in_subquery.limit.range", [1, 50])
                low, high = int(limit_range[0]), int(limit_range[1])
                select_node.set_limit_clause(LimitNode(child_ctx.rng.randint(low, high)))
            return select_node
        finally:
            child_ctx.scope_resolver.pop_scope()

    def _between(self, ctx, request: GenerationRequest, negate: bool | None = None) -> Generated:
        candidates = []
        for _ in range(10):
            symbol = self._choose_column(ctx, request, orderable_only=True)
            if symbol.category in {"numeric", "datetime"}:
                candidates.append(symbol)
        symbol = candidates[0] if candidates else self._choose_column(ctx, request, orderable_only=True)
        category = symbol.category if symbol.category in {"numeric", "datetime"} else "numeric"

        if negate is None:
            operator = ctx.rng.choice(["BETWEEN", "NOT BETWEEN"])
        else:
            operator = "NOT BETWEEN" if negate else "BETWEEN"
        node = ComparisonNode(operator)
        node.add_child(ColumnReferenceNode(column_symbol_to_column(symbol), symbol.table_alias))
        if category == "datetime":
            first = LiteralNode("2023-01-01 00:00:00", "DATETIME")
            second = LiteralNode("2023-12-31 23:59:59", "DATETIME")
        else:
            low = ctx.rng.randint(0, 50)
            high = low + ctx.rng.randint(1, 50)
            first = LiteralNode(low, "INT")
            second = LiteralNode(high, "INT")
        first.metadata["category"] = category
        second.metadata["category"] = category
        node.add_child(first)
        node.add_child(second)
        return Generated(node=node, type_category="boolean", data_type="BOOLEAN", referenced_columns={symbol.qualified_name})

    def _like(self, ctx, request: GenerationRequest, negate: bool | None = None) -> Generated:
        symbol = self._choose_string_column(ctx, request)
        if symbol is None:
            return self._comparison(ctx, request)
        if negate is None:
            operator = ctx.rng.choice(["LIKE", "NOT LIKE"])
        else:
            operator = "NOT LIKE" if negate else "LIKE"
        node = ComparisonNode(operator)
        node.add_child(ColumnReferenceNode(column_symbol_to_column(symbol), symbol.table_alias))
        pattern = ctx.rng.choice([
            f"sample_{ctx.rng.randint(1, 100)}",
            f"%sample_{ctx.rng.randint(1, 100)}",
            f"sample_{ctx.rng.randint(1, 100)}%",
            f"%sample_{ctx.rng.randint(1, 100)}%",
        ])
        literal = LiteralNode(pattern, "STRING")
        literal.metadata["category"] = "string"
        node.add_child(literal)
        return Generated(node=node, type_category="boolean", data_type="BOOLEAN", referenced_columns={symbol.qualified_name})

    def _regexp(self, ctx, request: GenerationRequest, negate: bool | None = None) -> Generated:
        symbol = self._choose_string_column(ctx, request)
        if symbol is None:
            return self._comparison(ctx, request)
        if negate is None:
            operator = ctx.rng.choice(["REGEXP", "NOT REGEXP", "RLIKE"])
        else:
            operator = "NOT REGEXP" if negate else ctx.rng.choice(["REGEXP", "RLIKE"])
        node = ComparisonNode(operator)
        node.add_child(ColumnReferenceNode(column_symbol_to_column(symbol), symbol.table_alias))
        pattern = ctx.rng.choice([
            r"^sample_[0-9]+$",
            r"[a-zA-Z0-9]{3,12}",
            r".*[0-9]{2}.*",
        ])
        literal = LiteralNode(pattern, "STRING")
        literal.metadata["category"] = "string"
        node.add_child(literal)
        return Generated(node=node, type_category="boolean", data_type="BOOLEAN", referenced_columns={symbol.qualified_name})

    def _choose_string_column(self, ctx, request: GenerationRequest):
        relations = [
            relation for relation in (
                request.options.get("left_relation"),
                request.options.get("right_relation"),
            )
            if relation is not None
        ]
        if relations:
            columns = []
            for relation in relations:
                columns.extend(
                    col for col in relation.columns
                    if col.category == "string"
                    and col.category in ctx.dependency_resolver.ORDERABLE_CATEGORIES
                )
            return ctx.rng.choice(columns) if columns else None

        columns = [
            col for col in ctx.scope_resolver.visible_columns(category="string")
            if col.category in ctx.dependency_resolver.ORDERABLE_CATEGORIES
        ]
        return ctx.rng.choice(columns) if columns else None

    def _exists_select_subquery(self, ctx) -> SelectNode:
        child_ctx = ctx.fork(depth=ctx.depth + 1)
        if self._should_generate_subquery_set_operation(ctx, "exists_subquery"):
            return self.set_operation_generator.generate(
                child_ctx,
                GenerationRequest(
                    {
                        "as_subquery": True,
                        "correlate_subquery": True,
                        "allow_outer_refs": True,
                        "allow_cte": False,
                        "projection_expr_kind_weights": ctx.spec.get(
                            "subquery.exists_subquery.projection.expr_kinds",
                            ["literal", "column"],
                        ),
                        "from_config_prefix": "subquery.exists_subquery.from",
                        "clause_probabilities": self._subquery_clause_probabilities(
                            ctx,
                            "exists_subquery",
                        ),
                    }
                ),
            ).node
        child_ctx.scope_resolver.push_scope(allow_outer_refs=True)
        try:
            if self.from_generator:
                from_node = self.from_generator.generate(
                    child_ctx,
                    GenerationRequest({"config_prefix": "subquery.exists_subquery.from"}),
                ).node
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
            projection = self._subquery_projection(child_ctx, "exists_subquery", None)
            select_node.add_select_expression(projection.node, "subq_col_1")
            if child_ctx.rng.random() < float(child_ctx.spec.get("subquery.exists_subquery.where.enabled_prob", 0.0)):
                where_generated = self.generate(
                    child_ctx,
                    GenerationRequest(
                        {
                            "clause": "where",
                            "max_depth": child_ctx.spec.get("subquery.exists_subquery.where.max_depth", 1),
                        }
                    ),
                )
                select_node.set_where_clause(where_generated.node)
            self.add_subquery_correlation(child_ctx, select_node)
            self._apply_subquery_grouping(child_ctx, select_node)
            wants_order_by = child_ctx.rng.random() < float(
                child_ctx.spec.get("subquery.exists_subquery.order_by.enabled_prob", 0.0)
            )
            wants_limit = (
                not self._disable_nested_limit(child_ctx)
                and child_ctx.rng.random() < float(child_ctx.spec.get("subquery.exists_subquery.limit.enabled_prob", 0.0))
            )
            if not projection.used_aggregate and (wants_order_by or wants_limit):
                order_by = self._subquery_order_by(child_ctx)
                if has_ordering(order_by):
                    select_node.set_order_by_clause(order_by)
            if wants_limit and has_ordering(select_node.order_by_clause):
                limit_range = child_ctx.spec.get("subquery.exists_subquery.limit.range", [1, 50])
                low, high = int(limit_range[0]), int(limit_range[1])
                select_node.set_limit_clause(LimitNode(child_ctx.rng.randint(low, high)))
            return select_node
        finally:
            child_ctx.scope_resolver.pop_scope()

    def _apply_subquery_grouping(self, ctx, select_node: SelectNode) -> None:
        select_generator = getattr(self.value_expr_generator, "select_generator", None)
        if select_generator is not None:
            select_generator._apply_grouping_dependencies(ctx, select_node)

    def _disable_nested_limit(self, ctx) -> bool:
        return bool(ctx.flags.get("monetdb_disable_nested_limit"))

    def _should_generate_subquery_set_operation(self, ctx, subquery_kind: str) -> bool:
        return (
            self.set_operation_generator is not None
            and ctx.should(
                f"subquery.{subquery_kind}.set_operation.enabled_prob",
                0.0,
            )
        )

    def _subquery_clause_probabilities(self, ctx, subquery_kind: str):
        prefix = f"subquery.{subquery_kind}"
        return {
            "where": ctx.spec.get(f"{prefix}.where.enabled_prob", 0.0),
            "having": 0.0,
            "order_by": ctx.spec.get(f"{prefix}.order_by.enabled_prob", 0.0),
            "limit": ctx.spec.get(f"{prefix}.limit.enabled_prob", 0.0),
        }

    def _subquery_projection(self, ctx, subquery_kind: str, expected_category=None) -> Generated:
        projection_kinds = ctx.spec.get(
            f"subquery.{subquery_kind}.projection.expr_kinds",
            ["literal"] if subquery_kind == "exists_subquery" else ["column"],
        )
        if isinstance(projection_kinds, dict):
            projection_kind_names = set(projection_kinds.keys())
        elif isinstance(projection_kinds, str):
            projection_kind_names = {projection_kinds}
        else:
            projection_kind_names = set(projection_kinds)
        if self.value_expr_generator:
            try:
                return self.value_expr_generator.generate(
                    ctx,
                    GenerationRequest(
                        {
                            "expected_category": expected_category,
                            "expr_kind_weights": projection_kinds,
                            "clause": "select",
                        }
                    ),
                )
            except Exception:
                pass
        if "column" in projection_kind_names:
            try:
                symbol = ctx.dependency_resolver.choose_column(
                    ctx,
                    ColumnRequest(category=expected_category, clause="select", orderable_only=expected_category is not None),
                )
                return Generated(
                    node=ColumnReferenceNode(column_symbol_to_column(symbol), symbol.table_alias),
                    type_category=symbol.category,
                    data_type=symbol.data_type,
                    referenced_columns={symbol.qualified_name},
                )
            except Exception:
                pass
        if "literal" in projection_kind_names and self.value_expr_generator:
            return self.value_expr_generator._literal(ctx, expected_category)
        if expected_category:
            raise ValueError(
                f"No subquery projection available for category={expected_category}"
            )
        literal = LiteralNode(1, "INT")
        literal.metadata["category"] = "numeric"
        return Generated(node=literal, type_category="numeric", data_type="INT")

    def _subquery_order_by(self, ctx):
        try:
            symbol = ctx.dependency_resolver.choose_column(
                ctx,
                ColumnRequest(clause="order_by", orderable_only=True),
            )
        except Exception:
            return None
        order_by = OrderByNode()
        order_by.add_expression(
            ColumnReferenceNode(column_symbol_to_column(symbol), symbol.table_alias),
            ctx.rng.choice(["ASC", "DESC"]),
        )
        return order_by

    def _choose_column(self, ctx, request: GenerationRequest, orderable_only: bool = False):
        relations = [
            relation for relation in (
                request.options.get("left_relation"),
                request.options.get("right_relation"),
            )
            if relation is not None
        ]
        if relations:
            columns = []
            for relation in relations:
                columns.extend(relation.columns)
            if orderable_only:
                columns = [
                    col for col in columns
                    if col.category in ctx.dependency_resolver.ORDERABLE_CATEGORIES
                ]
            if columns:
                return ctx.rng.choice(columns)
        return ctx.dependency_resolver.choose_column(
            ctx,
            ColumnRequest(
                clause=request.options.get("clause", "where"),
                orderable_only=orderable_only,
            ),
        )

    def _base_type(self, data_type: str) -> str:
        return (data_type or "").split("(", 1)[0].upper()

    def _is_type_compatible(self, left_type: str, right_type: str) -> bool:
        left = self._base_type(left_type)
        right = self._base_type(right_type)
        if left == right:
            return True
        if left in self.NUMERIC_TYPES and right in self.NUMERIC_TYPES:
            return True
        if left in self.STRING_TYPES and right in self.STRING_TYPES:
            return True
        if left in self.DATETIME_TYPES and right in self.DATETIME_TYPES:
            return True
        if left in self.BOOLEAN_TYPES and right in self.BOOLEAN_TYPES:
            return True
        return False

    def _is_literal_safe(self, symbol) -> bool:
        base = self._base_type(symbol.data_type)
        return (
            base in self.NUMERIC_TYPES
            or base in self.STRING_TYPES
            or base in self.DATETIME_TYPES
            or base in self.BOOLEAN_TYPES
        )

    def _expr_category(self, expr) -> str:
        metadata = getattr(expr, "metadata", {}) or {}
        category = metadata.get("category")
        if category:
            return category
        data_type = self._expr_data_type(expr)
        base = self._base_type(data_type)
        if base in self.NUMERIC_TYPES:
            return "numeric"
        if base in self.STRING_TYPES:
            return "string"
        if base in self.DATETIME_TYPES:
            return "datetime"
        if base in self.BOOLEAN_TYPES:
            return "boolean"
        return "any"

    def _expr_data_type(self, expr) -> str:
        metadata = getattr(expr, "metadata", {}) or {}
        return metadata.get("return_type") or metadata.get("data_type") or getattr(expr, "data_type", "")

    def _comparison_data_type(self, expr, category: str) -> str:
        if category == "string":
            return "STRING"
        if category == "numeric":
            data_type = self._expr_data_type(expr)
            return data_type if self._base_type(data_type) in self.NUMERIC_TYPES else "INT"
        if category == "datetime":
            data_type = self._expr_data_type(expr)
            return data_type if self._base_type(data_type) in self.DATETIME_TYPES else "DATE"
        if category == "boolean":
            return "BOOLEAN"
        return self._expr_data_type(expr)
