"""ValScope-style append-only diagnostics for unexpected comparison results."""

from dataclasses import asdict
from datetime import datetime, timezone
import json
from pathlib import Path

from .artifacts import _json_value


PROJECT_ROOT = Path(__file__).resolve().parents[1]


def record_comparison_failure(round_dir, dialect, candidate, comparison, original, mutated,
                              *, query_index, candidate_index, connector, connection,
                              numeric_tolerance=0):
    """Record only proved relation violations, retaining the round's inputs.

    Plans are diagnostic evidence. Failure to obtain them must not hide a
    mismatch or turn it into an execution error. Use the existing session so
    schema selection, temporary tables and session settings match the pair.
    """
    if comparison.status != "failed":
        return None

    directory = Path(round_dir).resolve()
    db_type = connector.name.upper()
    relative_path = Path("invalid_mutation") / db_type / f"Mutator_{db_type}_invalid_mutations.log"
    path = PROJECT_ROOT / relative_path
    round_number = int(directory.name[5:])
    mutation = candidate.mutation

    def plan(sql):
        try:
            return connector.explain(connection, sql).to_dict()
        except Exception as error:
            return {"plan_capture_error": {"type": type(error).__name__, "message": str(error)}}

    original_plan, mutated_plan = plan(mutation.original_sql), plan(mutation.sql)

    def formatted(value):
        return json.dumps(_json_value(value), ensure_ascii=False, indent=2, allow_nan=False)

    text = "\n".join((
        "=== Unexpected Mutation Result Mismatch ===",
        f"Timestamp: {datetime.now(timezone.utc).isoformat()}",
        f"Database dialect: {dialect}",
        f"Round: {directory.name}",
        f"Round number: {round_number}",
        f"Round directory: {directory}",
        f"Query: {query_index}",
        f"Candidate: {candidate_index}",
        f"Schema file: {(directory / 'schema.sql').resolve()}",
        f"Queries file: {(directory / 'queries.sql').resolve()}",
        f"Mutation operator: {mutation.name}",
        f"Mutation type: {mutation.mutation_type.value}",
        f"Local direction: {mutation.direction.value}",
        f"Mutation node path: {list(mutation.node_path)}",
        f"Numeric tolerance: {numeric_tolerance}",
        f"Failure reason: {comparison.reason}",
        "Final comparison contract:\n" + formatted(asdict(candidate.contract)),
        "Original SQL:\n" + mutation.original_sql.rstrip("; \n") + ";",
        "Mutated SQL:\n" + mutation.sql.rstrip("; \n") + ";",
        "Original query index usage / EXPLAIN:\n" + formatted(original_plan),
        "Mutated query EXPLAIN:\n" + formatted(mutated_plan),
        f"Original result set size: {len(original.rows)}",
        f"Mutated result set size: {len(mutated.rows)}",
        "Original column names: " + formatted(original.columns),
        "Mutated column names: " + formatted(mutated.columns),
        "Original result set:\n" + formatted(original.rows),
        "Mutated result set:\n" + formatted(mutated.rows),
        "Propagation trace:\n" + formatted(candidate.propagation.to_dict()),
        "\n",
    ))
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as stream:
        stream.write(text)
        stream.flush()
    return {"report": str(path.resolve()), "round": round_number, "original_plan": original_plan,
            "mutated_plan": mutated_plan}
