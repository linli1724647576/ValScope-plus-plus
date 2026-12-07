"""SELECT projection generation."""

from ..types import Generated, GenerationRequest
from .utils import rand_range


class ProjectionGenerator:
    """Generate SELECT list expressions and register output columns."""

    def __init__(self, value_expr_generator):
        self.value_expr_generator = value_expr_generator

    def generate(self, ctx, request: GenerationRequest | None = None) -> Generated:
        request = request or GenerationRequest()
        requested_count = request.options.get("count")
        count_cfg = ctx.spec.get("select.projection.count", [1, 4])
        count = int(requested_count) if requested_count is not None else rand_range(ctx.rng, count_cfg, 1, 4)
        categories = request.options.get("categories") or []
        data_types = request.options.get("data_types") or []
        allow_literal_fallback = bool(request.options.get("allow_literal_fallback", False))
        alias_prefix = request.options.get("alias_prefix")
        expr_kind_weights = request.options.get("expr_kind_weights")
        output_columns = []
        nodes = []
        for idx in range(count):
            expected_category = categories[idx] if idx < len(categories) else None
            expected_data_type = data_types[idx] if idx < len(data_types) else None
            try:
                generated = self.value_expr_generator.generate(
                    ctx,
                    GenerationRequest(
                        {
                            "clause": "select",
                            "expected_category": expected_category,
                            "expected_data_type": expected_data_type,
                            "cast_literal": allow_literal_fallback,
                            "expr_kind_weights": expr_kind_weights,
                            "strict_expr_kind": request.options.get(
                                "strict_expr_kind", False
                            ),
                        }
                    ),
                )
            except ValueError:
                if not allow_literal_fallback or expected_category is None:
                    raise
                generated = self.value_expr_generator._typed_literal(
                    ctx,
                    expected_category,
                    expected_data_type,
                )
            self._persist_expression_type(generated)
            alias = f"{alias_prefix}_col_{idx + 1}" if alias_prefix else f"col_{idx + 1}"
            symbol = ctx.dependency_resolver.register_select_expr(ctx, generated.node, alias, generated)
            output_columns.append(symbol)
            nodes.append((generated.node, alias))
            if generated.used_aggregate:
                ctx.flags["aggregate_used"] = True
            if generated.used_window:
                ctx.flags["window_used"] = True
        return Generated(node=nodes, output_columns=output_columns)

    def _persist_expression_type(self, generated: Generated) -> None:
        """Keep projected AST metadata usable after crossing a subquery boundary."""

        metadata = generated.node.metadata
        if generated.data_type:
            metadata["data_type"] = generated.data_type
            if "return_type" in metadata:
                metadata["return_type"] = generated.data_type
        if generated.type_category:
            metadata["category"] = generated.type_category
