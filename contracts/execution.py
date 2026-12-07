"""Driver-independent, materialized SQL result."""

from dataclasses import dataclass


@dataclass(frozen=True)
class QueryResult:
    columns: tuple[str, ...]
    rows: tuple[tuple, ...]

    def to_dict(self):
        return {"columns": self.columns, "rows": self.rows, "row_count": len(self.rows)}
