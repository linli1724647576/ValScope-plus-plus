"""Contracts shared by semantic groups and the serial pipeline."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Literal

from ast_nodes.ast_node import ASTNode

Sign = Literal[-1, 1] | None


@dataclass(frozen=True)
class PropagationState:
    """Directions describe proved changes, never unknown effects.

    set_direction concerns row/group existence and multiplicity under the
    recorded alignment. value_direction concerns corresponding surviving rows.
    The two may change together. Predicate set direction uses F < U < T.
    injective_rows allows joint changes when full group keys are not visible;
    the surviving side must admit a duplicate-preserving row/value matching.
    column_directions records individual signs when output columns differ;
    value_direction is then None, while has_value_changes remains true.
    """

    set_direction: Sign = None
    value_direction: Sign = None
    domain: str = "relation"
    value_columns: tuple[int, ...] = ()
    key_columns: tuple[int, ...] = ()
    alignment: str = "unchanged_rows"
    excluded_columns: tuple[int, ...] = ()
    column_directions: tuple[tuple[int, int], ...] = ()

    @property
    def has_value_changes(self):
        return self.value_direction is not None or bool(self.column_directions)

    def direction_for(self, column):
        return dict(self.column_directions).get(column, self.value_direction)

    @property
    def is_unchanged(self):
        """Both dimensions are proved unchanged, rather than unknown."""
        return self.set_direction is None and not self.has_value_changes

    def __post_init__(self):
        if any(d is not None and (type(d) is not int or d not in (-1, 1))
               for d in (self.set_direction, self.value_direction)):
            raise ValueError("Directions must be +1, -1 or None (unchanged)")


@dataclass(frozen=True)
class InputPort:
    role: str
    owner_path: tuple[int, ...]
    child_group: str


@dataclass(frozen=True)
class NodeGroup:
    group_id: str
    kind: str
    root: ASTNode
    root_path: tuple[int, ...]
    members: tuple[ASTNode, ...]
    input_ports: tuple[InputPort, ...]
    parent_group: str | None


@dataclass(frozen=True)
class Requirement:
    kind: str
    subject: str
    status: str  # proved / disproved / unknown


@dataclass(frozen=True)
class PropagationStep:
    group_id: str
    group_kind: str
    group_path: tuple[int, ...]
    entry_role: str
    rule: str
    input_state: PropagationState
    output_state: PropagationState | None
    requirements: tuple[Requirement, ...] = ()
    rejection: str | None = None


@dataclass(frozen=True)
class Rejection:
    reason: str
    node_path: tuple[int, ...]
    group_id: str | None
    role: str


@dataclass(frozen=True)
class PropagationResult:
    accepted: bool
    state: PropagationState | None
    trace: tuple[PropagationStep, ...]
    rejection: Rejection | None = None

    @property
    def contract(self):
        """Only accepted analyses with a final state can reach comparison."""
        if not self.accepted or self.state is None:
            return None
        from .contract_builder import build_comparison_contract

        return build_comparison_contract(self.state)

    def to_dict(self) -> dict:
        # JSON encoders serialize the tuples as arrays, including paths.
        return asdict(self)
