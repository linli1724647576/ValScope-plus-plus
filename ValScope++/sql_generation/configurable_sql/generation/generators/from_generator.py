"""FROM clause generation for configurable SQL."""

from ast_nodes import ColumnReferenceNode, ComparisonNode, FromNode, LiteralNode, SubqueryNode, ValuesNode
from ast_nodes.table_function_node import TableFunctionNode
from ast_nodes.sql_syntax_nodes import Binary, Cast, Function, Identifier
from data_structures.column import Column
from data_structures.table import Table

from ..types import ColumnSymbol, Generated, GenerationRequest
from ..resolvers.scope_resolver import column_symbol_to_column
from .utils import next_alias, weighted_choice


class FromGenerator:
    """Generate table sources and simple joins."""

    def __init__(self, select_generator=None, on_condition_generator=None):
        self.select_generator = select_generator
        self.on_condition_generator = on_condition_generator
        self.set_operation_generator = None

    def generate(self, ctx, request: GenerationRequest | None = None) -> Generated:
        if not ctx.tables:
            raise ValueError("No tables available for configurable SQL generation")

        from_node = FromNode()
        prefix = (request.options.get("config_prefix") if request else None) or "select.from"
        source_kinds = self._supported_source_kinds(ctx, self._cfg(ctx, prefix, "source_kinds", {"table": 1.0}), prefix)
        source_kind = weighted_choice(ctx.rng, source_kinds, "table")

        if source_kind == "values":
            first_alias = next_alias(ctx, "v")
            first_table, first_relation = self._values_source(ctx, first_alias)
            from_node.add_table(first_table, first_alias)
        elif source_kind == "table_function":
            first_alias = next_alias(ctx, "tf")
            first_table, first_relation = self._table_function(ctx, first_alias, prefix, correlated=False)
            from_node.add_table(first_table, first_alias)
        elif source_kind == "cte" and self._has_ctes(ctx):
            first_table = ctx.rng.choice(self._cte_tables(ctx))
            first_alias = next_alias(ctx)
            from_node.add_table(first_table, first_alias)
            first_relation = ctx.scope_resolver.register_table(first_table, first_alias)
        elif source_kind == "derived_table" and self._can_generate_derived(ctx):
            first_alias = next_alias(ctx, "sq")
            subquery_node, first_relation = self._derived_table(ctx, first_alias, prefix)
            from_node.add_table(subquery_node, first_alias)
            first_table = None
        else:
            first_table = ctx.rng.choice(self._base_tables(ctx))
            first_alias = next_alias(ctx)
            from_node.add_table(first_table, first_alias)
            first_relation = ctx.scope_resolver.register_table(first_table, first_alias)

        max_joins = int(self._cfg(ctx, prefix, "max_joins", 1) or 0)

        if source_kind in {"join", "lateral_subquery"} and max_joins > 0:
            join_types = self._cfg(ctx, prefix, "join_types", ["INNER"])
            join_count = ctx.rng.randint(1, max_joins)
            used_base_tables = {id(first_table)} if isinstance(first_table, Table) else set()
            joined_relations = [first_relation]
            for join_index in range(join_count):
                styles = dict(self._cfg(ctx, prefix, "join_styles", {"on": 1.0}))
                # A self-join has matching names and types, so NATURAL remains reachable
                # even when the schema's different tables have incompatible columns.
                prefer_natural = (
                    source_kind == "join" and join_index == 0 and isinstance(first_table, Table)
                    and ctx.dialect.supports_generation_syntax("natural_join")
                    and ctx.rng.random() < float(styles.get("natural", 0.0))
                )
                if prefer_natural:
                    join_source = first_table
                    join_alias = next_alias(ctx)
                    join_relation = ctx.scope_resolver.register_table(join_source, join_alias)
                else:
                    join_source, join_alias, join_relation = self._join_source(
                        ctx, used_base_tables, prefix,
                        forced_kind="lateral_subquery" if source_kind == "lateral_subquery" else None,
                    )
                left_relation = ctx.rng.choice(joined_relations)
                join_type = ctx.rng.choice(join_types) if join_types else "INNER"
                if getattr(join_source, "metadata", {}).get("lateral") or isinstance(join_source, TableFunctionNode):
                    # Correlated RHS sources cannot be right/full joined.
                    eligible_types = [kind for kind in join_types if kind.upper() in {"INNER", "LEFT", "CROSS"}]
                    if getattr(join_source, "metadata", {}).get("lateral"):
                        eligible_types = [kind for kind in eligible_types
                                          if ctx.dialect.supports_lateral_join_type(kind)]
                    join_type = ctx.rng.choice(eligible_types) if eligible_types else "INNER"
                join_type = join_type.upper()
                if join_type in {"SEMI", "ANTI"} and not ctx.dialect.supports_generation_syntax("semi_anti_join"):
                    join_type = "INNER"
                if prefer_natural:
                    join_type = "INNER"
                if join_type in {"SEMI", "ANTI"} and (join_index or not isinstance(join_source, Table)):
                    join_type = "INNER"
                if join_type in {"SEMI", "ANTI"}:
                    compatible = [(left, right) for left in left_relation.columns
                                  for right in join_relation.columns
                                  if left.data_type == right.data_type]
                    if compatible:
                        left, right = ctx.rng.choice(compatible)
                        condition = ComparisonNode("=",
                            ColumnReferenceNode(column_symbol_to_column(left), left.table_alias),
                            ColumnReferenceNode(column_symbol_to_column(right), right.table_alias))
                    else:
                        join_type = "INNER"
                        condition = self._join_condition(ctx, left_relation, join_relation)
                else:
                    condition = None if join_type == "CROSS" else self._join_condition(ctx, left_relation, join_relation)
                using_columns = []
                natural = False
                if (join_type == "INNER" and join_index == 0
                        and not getattr(join_source, "metadata", {}).get("lateral")):
                    common = self._common_columns(left_relation, join_relation)
                    if not common or not ctx.dialect.supports_generation_syntax("join_using"):
                        styles.pop("using", None)
                    if (not common or len(common) != len({column.name for column in left_relation.columns}
                                                       & {column.name for column in join_relation.columns})
                            or not ctx.dialect.supports_generation_syntax("natural_join")):
                        styles.pop("natural", None)
                    style = "natural" if prefer_natural else weighted_choice(ctx.rng, styles, "on")
                    if style == "using":
                        using_columns = [ctx.rng.choice(common)]
                        condition = None
                    elif style == "natural":
                        natural = True
                        condition = None
                from_node.add_join(join_type, join_source, join_alias, condition,
                                   using_columns=using_columns, natural=natural)
                if join_type in {"SEMI", "ANTI"}:
                    ctx.scope_resolver.current_scope().relations.pop(join_alias, None)
                else:
                    joined_relations.append(join_relation)
                if isinstance(join_source, Table):
                    used_base_tables.add(id(join_source))

        return Generated(node=from_node)

    def _can_generate_derived(self, ctx) -> bool:
        max_depth = int(ctx.spec.get("subquery.max_depth", ctx.max_depth) or ctx.max_depth)
        return self.select_generator is not None and ctx.depth < max_depth

    def _derived_table(self, ctx, alias: str, prefix: str = "select.from", lateral=False):
        child_ctx = ctx.fork(depth=ctx.depth + 1)
        previous_disable_nested_limit = ctx.flags.get("monetdb_disable_nested_limit")
        if str(getattr(getattr(ctx, "dialect", None), "name", "")).upper() == "MONETDB":
            ctx.flags["monetdb_disable_nested_limit"] = True
        try:
            generator = self.select_generator
            if (
                self.set_operation_generator is not None
                and self._should_generate_derived_set_operation(ctx, prefix)
            ):
                generator = self.set_operation_generator
            generated = generator.generate(
                child_ctx,
                GenerationRequest({
                    "as_subquery": True, "allow_cte": False,
                    "allow_outer_refs": lateral, "correlate_subquery": lateral,
                    "correlation_probability": 1.0 if lateral else None,
                }),
            )
        finally:
            if previous_disable_nested_limit is None:
                ctx.flags.pop("monetdb_disable_nested_limit", None)
            else:
                ctx.flags["monetdb_disable_nested_limit"] = previous_disable_nested_limit
        subquery_node = SubqueryNode(generated.node, alias)
        subquery_node.metadata["lateral"] = lateral
        relation = ctx.dependency_resolver.build_derived_relation(ctx, subquery_node, alias)
        return subquery_node, relation

    def _join_source(self, ctx, used_base_tables, prefix: str, forced_kind=None):
        join_source_kinds = self._supported_source_kinds(ctx, self._cfg(ctx, prefix, "join_source_kinds", {"table": 1.0}), prefix)
        join_source_kind = forced_kind or weighted_choice(ctx.rng, join_source_kinds, "table")
        if join_source_kind == "table_function":
            alias = next_alias(ctx, "tf")
            source, relation = self._table_function(ctx, alias, prefix, correlated=True)
            return source, alias, relation
        if join_source_kind == "lateral_subquery" and self._can_generate_derived(ctx):
            alias = next_alias(ctx, "sq")
            source, relation = self._derived_table(ctx, alias, prefix, lateral=True)
            return source, alias, relation
        if join_source_kind == "cte" and self._has_ctes(ctx):
            join_table = ctx.rng.choice(self._cte_tables(ctx))
            join_alias = next_alias(ctx)
            join_relation = ctx.scope_resolver.register_table(join_table, join_alias)
            return join_table, join_alias, join_relation
        if join_source_kind == "derived_table" and self._can_generate_derived(ctx):
            join_alias = next_alias(ctx, "sq")
            join_source, join_relation = self._derived_table(ctx, join_alias, prefix)
            return join_source, join_alias, join_relation

        candidates = self._base_tables(ctx)
        unused_candidates = [table for table in candidates if id(table) not in used_base_tables]
        if unused_candidates:
            candidates = unused_candidates
        join_table = ctx.rng.choice(candidates)
        join_alias = next_alias(ctx)
        join_relation = ctx.scope_resolver.register_table(join_table, join_alias)
        return join_table, join_alias, join_relation

    def _supported_source_kinds(self, ctx, kinds, prefix):
        return {
            kind: weight for kind, weight in kinds.items()
            if (kind != "lateral_subquery" or (
                ctx.dialect.supports_lateral_derived() and self._can_generate_derived(ctx)
            )) and (kind != "table_function" or self._table_function_names(ctx, prefix))
            and (kind != "values" or ctx.dialect.supports_generation_syntax("values_source"))
        } or {"table": 1.0}

    @staticmethod
    def _common_columns(left_relation, right_relation):
        right = {column.name: column for column in right_relation.columns}
        return [column.name for column in left_relation.columns
                if column.name in right
                and column.data_type == right[column.name].data_type]

    def _values_source(self, ctx, alias):
        values = ValuesNode([[LiteralNode(ctx.rng.randint(1, 10), "INT")]
                             for _ in range(ctx.rng.randint(1, 3))])
        source = SubqueryNode(values, alias, column_aliases=[Identifier(["value"])])
        source.column_alias_map = {"value": ("value", "INT", "numeric")}
        relation = ctx.scope_resolver.register_derived(
            alias, "VALUES", source,
            [ColumnSymbol("value", alias, "INT", "numeric", False)],
        )
        return source, relation

    def _table_function_names(self, ctx, prefix):
        configured = self._cfg(ctx, prefix, "table_function.functions", ["GENERATE_SERIES"])
        supported = ctx.dialect.supported_table_functions()
        return [name.upper() for name in configured if name.upper() in supported]

    def _table_function(self, ctx, alias, prefix, correlated):
        name = ctx.rng.choice(self._table_function_names(ctx, prefix))
        upper_bound = LiteralNode(ctx.rng.randint(1, 3), "BIGINT")
        if correlated:
            candidates = [column for column in ctx.scope_resolver.local_columns()
                          if column.data_type.upper().split("(")[0].strip() in {
                              "INT", "INTEGER", "SMALLINT", "BIGINT", "TINYINT", "MEDIUMINT",
                          }]
            if candidates:
                symbol = ctx.rng.choice(candidates)
                reference = ColumnReferenceNode(column_symbol_to_column(symbol), symbol.table_alias)
                remainder = Binary(Cast(reference, "BIGINT"), "%", LiteralNode(3, "BIGINT"))
                upper_bound = Binary(Function("COALESCE", [
                    Function("ABS", [remainder]), LiteralNode(0, "BIGINT"),
                ]), "+", LiteralNode(1, "BIGINT"))
        function = Function(name, [LiteralNode(1, "BIGINT"), upper_bound])
        columns = [Column("value", "BIGINT", "numeric", False, alias)]
        node = TableFunctionNode(function, alias, ["value"], columns)
        relation = ctx.scope_resolver.register_derived(
            alias, name, node, [ColumnSymbol("value", alias, "BIGINT", "numeric", False)],
        )
        relation.relation_type = "table_function"
        return node, relation

    def _join_condition(self, ctx, left_relation, right_relation):
        if not self.on_condition_generator:
            raise ValueError("FromGenerator requires an ON condition generator for JOIN generation")
        return self.on_condition_generator.generate(
            ctx,
            GenerationRequest(
                {
                    "clause": "join_on",
                    "left_relation": left_relation,
                    "right_relation": right_relation,
                    "max_depth": ctx.spec.get("join_on.max_depth", 2),
                }
            ),
        ).node

    def _base_tables(self, ctx):
        return list(ctx.tables)

    def _cte_tables(self, ctx):
        return list(ctx.flags.get("cte_tables", []))

    def _has_ctes(self, ctx) -> bool:
        return bool(self._cte_tables(ctx))

    def _cfg(self, ctx, prefix: str, name: str, default):
        configured = ctx.spec.get(f"{prefix}.{name}", None)
        if configured is not None:
            return configured
        return ctx.spec.get(f"select.from.{name}", default)

    def _should_generate_derived_set_operation(self, ctx, prefix: str) -> bool:
        probability = ctx.spec.get(
            f"{prefix}.derived_table.set_operation.enabled_prob",
            None,
        )
        if probability is None:
            probability = ctx.spec.get(
                "select.from.derived_table.set_operation.enabled_prob",
                0.0,
            )
        return ctx.rng.random() < float(probability)
