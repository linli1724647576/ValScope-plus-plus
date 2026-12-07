"""Set operation generation for configurable SQL."""

from ast_nodes import SetOperationNode, WithSelectNode

from ..types import Generated, GenerationRequest
from ..type_groups import NUMERIC_BINARY, numeric_binary_member
from .utils import rand_range


class SetOperationGenerator:
    """Generate UNION/UNION ALL/EXCEPT/INTERSECT queries."""

    def __init__(self, select_generator):
        self.select_generator = select_generator

    def generate(self, ctx, request: GenerationRequest | None = None) -> Generated:
        request = request or GenerationRequest()
        operations = self._allowed_operations(ctx)
        if not operations:
            options = dict(request.options)
            options["allow_cte"] = False
            return self.select_generator.generate(
                ctx,
                GenerationRequest(options),
            )
        with_node = self._maybe_generate_top_level_ctes(ctx, request)
        operation = ctx.rng.choice(operations)
        node = SetOperationNode(operation)

        query_count = rand_range(ctx.rng, ctx.spec.get("set_operation.query_count", [2, 2]), 2, 2)
        requested_projection_count = request.options.get("projection_count")
        projection_count = (
            int(requested_projection_count)
            if requested_projection_count is not None
            else rand_range(ctx.rng, ctx.spec.get("set_operation.projection_count", [1, 3]), 1, 3)
        )
        mixed_operations = bool(ctx.spec.get("set_operation.mixed_operations", False))
        output_columns = []

        for idx in range(query_count):
            options = dict(request.options)
            options.update({
                "allow_cte": False,
                "as_subquery": bool(request.options.get("as_subquery", False)),
                "for_set_operation": True,
                "projection_count": projection_count,
            })
            if idx == 0:
                if request.options.get("projection_categories"):
                    options["projection_categories"] = request.options["projection_categories"]
                if request.options.get("projection_data_types"):
                    options["projection_data_types"] = request.options["projection_data_types"]
            else:
                options["projection_categories"] = categories
                options["projection_data_types"] = data_types
                options = self._following_select_options(ctx, options)
            if not ctx.dialect.supports_ordered_set_left_operand():
                clause_probabilities = dict(options.get("clause_probabilities") or {})
                clause_probabilities.update({"order_by": 0.0, "limit": 0.0})
                options["clause_probabilities"] = clause_probabilities
            generated = self.select_generator.generate(
                ctx,
                GenerationRequest(options),
            )
            if idx == 0:
                output_columns = generated.output_columns
                categories = [self._output_category(column) for column in generated.output_columns]
                data_types = [column.data_type for column in generated.output_columns]
            if idx == 0 or not mixed_operations:
                node.add_query(generated.node)
            else:
                node.add_query(generated.node, ctx.rng.choice(operations))

        if with_node:
            return Generated(node=WithSelectNode(with_node, node), output_columns=output_columns)
        return Generated(node=node, output_columns=output_columns)

    @staticmethod
    def _following_select_options(ctx, options):
        """Keep non-leading set branches type-compatible and structurally simple."""
        prefix = "set_operation.following_select"
        result = dict(options)
        projection_weights = ctx.spec.get(
            f"{prefix}.projection.expr_kinds",
            {"column": 0.85, "literal": 0.15},
        )
        projection_weights = {
            str(kind): float(weight)
            for kind, weight in dict(projection_weights).items()
            if str(kind) in {"column", "literal"} and float(weight) > 0
        }
        if not projection_weights:
            projection_weights = {"column": 1.0}

        atom_weights = ctx.spec.get(
            f"{prefix}.where.atoms",
            {"comparison": 0.7, "is_null": 0.15, "is_not_null": 0.15},
        )
        atom_weights = {
            str(kind): float(weight)
            for kind, weight in dict(atom_weights).items()
            if str(kind) not in {
                "in_subquery", "not_in_subquery", "any_all_subquery",
                "exists_subquery", "not_exists_subquery",
            }
            and float(weight) > 0
        }
        if not atom_weights:
            atom_weights = {"comparison": 1.0}

        clause_probabilities = dict(result.get("clause_probabilities") or {})
        clause_probabilities.update({
            "where": float(ctx.spec.get(
                f"{prefix}.where.enabled_prob", 0.2
            )),
            "having": 0.0,
            "order_by": 0.0,
            "limit": 0.0,
        })
        where_options = dict(result.get("where_options") or {})
        where_options.update({
            "max_depth": int(ctx.spec.get(f"{prefix}.where.max_depth", 1)),
            "atom_weights": atom_weights,
            "comparison_expr_kinds": ["column", "literal"],
        })
        result.update({
            "distinct_probability": 0.0,
            "from_config_prefix": f"{prefix}.from",
            "projection_expr_kind_weights": projection_weights,
            "projection_strict_expr_kind": True,
            "clause_probabilities": clause_probabilities,
            "where_options": where_options,
        })
        return result

    def _output_category(self, column):
        if numeric_binary_member(column.category, column.data_type):
            return NUMERIC_BINARY
        data_type = str(column.data_type or "").split("(", 1)[0].strip().upper()
        if data_type == "TIME":
            return "time"
        return column.category or "any"

    def _maybe_generate_top_level_ctes(self, ctx, request: GenerationRequest):
        if ctx.depth != 0 or request.options.get("as_subquery"):
            return None
        if not hasattr(self.select_generator, "_maybe_generate_ctes"):
            return None
        return self.select_generator._maybe_generate_ctes(
            ctx,
            GenerationRequest({"allow_cte": True}),
        )

    def _allowed_operations(self, ctx):
        configured = list(ctx.spec.get("set_operation.operation_types", ["UNION", "UNION ALL"]))
        allowed = []
        for operation in configured:
            normalized = operation.upper()
            if normalized in {"UNION", "UNION ALL"} and not ctx.dialect.supports_union_operator():
                continue
            if normalized == "EXCEPT" and not ctx.dialect.supports_except_operator():
                continue
            if normalized == "INTERSECT" and not ctx.dialect.supports_intersect_operator():
                continue
            allowed.append(normalized)
        return allowed
