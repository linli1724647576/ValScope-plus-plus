"""Grammar execution facade for configurable SQL generation."""

from collections.abc import Mapping

from ..generation.types import GenerationRequest
from ..generation.generators.utils import weighted_choice


class GrammarExecutor:
    """Resolve a root grammar symbol and invoke its registered generator."""

    def __init__(self, spec, registry):
        self.spec = spec
        self.registry = registry

    def generate(self, ctx, symbol: str | None = None):
        root = symbol or self._choose_root(ctx)
        generator = self.registry.resolve(root)
        return generator.generate(ctx, GenerationRequest())

    def _choose_root(self, ctx) -> str:
        roots = self.spec.get("query.roots", None)
        fallback = self.spec.get("query.root", "select")
        if roots is None:
            return fallback
        if not isinstance(roots, Mapping):
            raise TypeError("query.roots must be a mapping of grammar symbols to weights")
        return weighted_choice(ctx.rng, roots, fallback)
