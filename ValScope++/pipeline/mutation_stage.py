"""Serial handoff of each mutant to the downstream workflow."""

from collections.abc import Callable, Iterator
from typing import TypeVar

from contracts.candidate import CandidateRecord
from mutator import Mutator
from propagation import PropagationAnalyzer


T = TypeVar("T")


def process_candidates(sql: str, process: Callable[[CandidateRecord], T], *,
                       mutator: Mutator,
                       analyzer: PropagationAnalyzer | None = None,
                       on_rejected: Callable[[CandidateRecord], None] | None = None,
                       skip_candidates: int = 0,
                       ) -> Iterator[T]:
    """Analyze and finish one candidate before materializing its successor.

    Reject unsupported candidates before execution, optionally recording them
    through on_rejected. Handlers are synchronous; an exception stops iteration
    before another mutation is generated.
    """
    analyzer = analyzer or PropagationAnalyzer()
    for index, mutation in enumerate(mutator.mutate(sql)):
        if index < skip_candidates:
            continue
        candidate = CandidateRecord(mutation, analyzer.analyze(mutation))
        if not candidate.propagation.accepted:
            if on_rejected is not None:
                on_rejected(candidate)
            continue
        yield process(candidate)


