"""Pipeline-owned handoff, keeping analysis separate from the mutation."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from propagation.models import PropagationResult
    from .comparison import ComparisonContract
    from .mutation import Mutation


@dataclass(frozen=True)
class CandidateRecord:
    mutation: Mutation
    propagation: PropagationResult

    @property
    def contract(self) -> ComparisonContract | None:
        return self.propagation.contract

    def to_dict(self) -> dict:
        """Retain the existing artifact shape while separating runtime data."""
        return {**self.mutation.to_dict(), "propagation": self.propagation.to_dict()}
