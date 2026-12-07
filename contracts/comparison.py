"""Result-only comparison contracts; no AST or propagation dependency."""
from dataclasses import asdict, dataclass
from typing import Literal

Sign = Literal[-1, 1] | None

@dataclass(frozen=True)
class ComparisonContract:
    """Directions describe proved changes, never unknown effects.

    set_direction concerns row/group existence and multiplicity under the
    recorded alignment. value_direction concerns corresponding surviving rows.
    The two may change together. Only a relation domain is comparable.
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
class ComparisonResult:
    status: str  # passed / failed / incomparable
    reason: str
    original_rows: int
    mutated_rows: int
    matched_rows: int = 0

    def to_dict(self):
        return asdict(self)
