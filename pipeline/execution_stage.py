"""Initialize one round, then execute and compare each accepted candidate."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from decimal import Decimal
import json
from pathlib import Path
import sys

from comparison import compare_results
from mutator import Mutator
from propagation import PropagationAnalyzer
from sql_generation.dialects.registry import get_dialect
from sql_generation.dialects.connectors.session import SessionRecoveryError

from .mutation_stage import process_candidates
from .artifacts import _json_value
from .failure_report import record_comparison_failure
from .checkpoint import ArtifactWriteError, atomic_json, fingerprint, load_checkpoint


class _SkipQuery(Exception):
    """Do not execute a disconnected original again for another candidate."""


@dataclass(frozen=True)
class ExecutionSummary:
    queries: int = 0
    candidates: int = 0
    rejected: int = 0
    passed: int = 0
    failed: int = 0
    incomparable: int = 0
    execution_errors: int = 0
    analysis_errors: int = 0
    setup_errors: int = 0
    total_queries: int = 0
    completed_queries: int = 0
    recovery_errors: int = 0
    skipped_queries: int = 0
    artifact_errors: int = 0
    round_status: str = "pending"
    abort_reason: str | None = None


def execute_round(round_dir: str | Path, *, dialect: str = "MYSQL",
                  db_config: dict | None = None, analyzer: PropagationAnalyzer | None = None,
                  numeric_tolerance=0, resume: bool = False) -> ExecutionSummary:
    """Execute schema once via the dialect connector, preserving roundN target.

    Artifacts are streamed to results.jsonl and mutations.sql; each candidate
    finishes propagation, execution and comparison before the next is created.
    Rejected candidates execute neither query. Query errors are distinct from
    relation violations. Setup errors abort the round and leave a summary.
    """
    round_dir = Path(round_dir)
    schema_path, queries_path = round_dir / "schema.sql", round_dir / "queries.sql"
    for path in (schema_path, queries_path):
        if not path.is_file():
            raise FileNotFoundError(path)
    numeric_tolerance = Decimal(str(numeric_tolerance))
    if not numeric_tolerance.is_finite() or numeric_tolerance < 0:
        raise ValueError("numeric_tolerance must be finite and non-negative")
    target = get_dialect(dialect, db_config)
    connector = target.connector
    if connector is None:
        raise RuntimeError(f"{dialect} has no connector")
    config = connector.round_config(db_config, round_dir)
    target.configure(config)
    analyzer = analyzer or PropagationAnalyzer()
    mutator = Mutator(dialect, db_config=config)
    counts = asdict(ExecutionSummary())
    summary_path = round_dir / "execution_summary.json"
    checkpoint_path = round_dir / "execution_checkpoint.json"
    identity = fingerprint(schema_path, queries_path, target.name, numeric_tolerance)
    saved = load_checkpoint(round_dir, identity) if resume else None
    if saved:
        counts.update(saved["summary"])
    for artifact in (summary_path, checkpoint_path, round_dir / "results.jsonl", round_dir / "mutations.sql"):
        if not resume and artifact.exists():
            raise FileExistsError(f"Execution artifacts already exist: {artifact}")
    query_index = counts["queries"] if saved else 0
    candidate_index = saved["candidate"] if saved else 0
    skip_query = saved.get("skip_query", False) if saved else False
    if saved and "skip_query" not in saved:
        # Compatibility with earlier checkpoints: a recorded original-side
        # disconnect must not be repeated merely because its flag was absent.
        with (round_dir / "results.jsonl").open(encoding="utf-8") as stream:
            for line in stream:
                record = json.loads(line)
                if (record.get("query") == query_index and record.get("stage") == "original"
                        and record.get("connection_recovery") is not None):
                    skip_query = True
                    break
    setup_statements = list(saved["session_statements"]) if saved else []
    counts.update(round_status="running", abort_reason=None)
    mode = "a" if resume else "x"
    with (round_dir / "results.jsonl").open(mode, encoding="utf-8") as records, \
            (round_dir / "mutations.sql").open(mode, encoding="utf-8") as mutations:
        def checkpoint():
            records.flush()
            mutations.flush()
            atomic_json(checkpoint_path, {
                "fingerprint": identity, "summary": counts,
                "candidate": candidate_index, "session_statements": setup_statements,
                "skip_query": skip_query,
                "artifact_sizes": {name: (round_dir / name).stat().st_size
                                   for name in ("results.jsonl", "mutations.sql")},
            })
            atomic_json(summary_path, counts)

        def write(record, *, persist_checkpoint=True):
            records.write(json.dumps(_json_value(record), ensure_ascii=False, allow_nan=False) + "\n")
            records.flush()
            if persist_checkpoint:
                checkpoint()

        def error_record(status, stage, error, **fields):
            write({"status": status, "stage": stage,
                   "error": {"type": type(error).__name__, "message": str(error)}, **fields})

        try:
            schema = tuple(connector.split_script(schema_path.read_text(encoding="utf-8")))
            statements = tuple(connector.split_script(queries_path.read_text(encoding="utf-8"), query_blocks=True))
            counts["total_queries"] = sum(connector.is_query(sql) for sql in statements)
            manager = (connector.resume_round_session(config, schema, setup_statements) if resume
                       else connector.open_round_session(config, schema))
            with manager as session:
                conn = session.connection

                def recover_connection(error):
                    nonlocal conn
                    recovery = session.recover(error)
                    conn = session.connection
                    return recovery

                def execution_error(stage, error, **fields):
                    counts["execution_errors"] += 1
                    if connector.is_connection_error(error):
                        try:
                            fields["server_diagnostics"] = connector.connection_diagnostics(config)
                        except Exception as diagnostic_error:
                            fields["server_diagnostics"] = {"error": str(diagnostic_error)}
                    try:
                        recovery = recover_connection(error)
                    except SessionRecoveryError as recovery_error:
                        error_record("execution_error", stage, error,
                                     connection_recovery={"status": "failed", "error": str(recovery_error)},
                                     **fields)
                        raise
                    if recovery is not None:
                        fields["connection_recovery"] = recovery
                    error_record("execution_error", stage, error, **fields)

                def refresh_schema():
                    nonlocal analyzer
                    columns = connector.schema_columns(conn)
                    analyzer = analyzer.with_schema(columns)
                    (round_dir / "schema_facts.json").write_text(
                        json.dumps(columns, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

                if type(analyzer) is PropagationAnalyzer:
                    refresh_schema()
                statement_query = 0
                resume_query = counts["queries"] if saved else 0
                resume_completed = counts["completed_queries"] if saved else 0
                restored_setups = len(setup_statements) if saved else 0
                seen_setups = 0
                for statement in statements:
                    if not connector.is_query(statement):
                        seen_setups += 1
                        if seen_setups <= restored_setups:
                            continue  # Already restored from the checkpoint.
                        # Session settings and USE from queries.sql are applied
                        # on the same session as both members of every pair.
                        session.execute_setup(statement)
                        setup_statements.append(statement)
                        if type(analyzer) is PropagationAnalyzer:
                            refresh_schema()
                        continue
                    statement_query += 1
                    if statement_query <= resume_completed:
                        continue
                    query_index = statement_query
                    if skip_query and query_index == resume_query:
                        counts["skipped_queries"] += 1
                        counts["completed_queries"] += 1
                        skip_query = False
                        write({"status": "query_skipped", "query": query_index,
                               "reason": "original_connection_error", "last_candidate": candidate_index})
                        continue
                    skip_query = False
                    skip = saved["candidate"] if saved and query_index == resume_query else 0
                    candidate_index = skip
                    counts["queries"] = query_index
                    checkpoint()

                    def rejected(candidate):
                        nonlocal candidate_index
                        candidate_index += 1
                        counts["candidates"] += 1
                        counts["rejected"] += 1
                        write({"query": query_index, "candidate": candidate_index,
                               "status": "rejected", "mutation": candidate.to_dict()})

                    def execute_candidate(candidate):
                        nonlocal candidate_index, skip_query
                        mutation = candidate.mutation
                        candidate_index += 1
                        counts["candidates"] += 1
                        fields = {"query": query_index, "candidate": candidate_index,
                                  "mutation": candidate.to_dict()}
                        mutations.write(f"-- query={query_index} candidate={candidate_index} operator={mutation.name}\n")
                        mutations.write("-- original\n" + mutation.original_sql.rstrip("; \n") + ";\n")
                        mutations.write("-- mutated\n" + mutation.sql.rstrip("; \n") + ";\n\n")
                        mutations.flush()
                        try:
                            original = connector.execute(conn, mutation.original_sql)
                        except Exception as error:
                            # All candidates share this original. Re-executing
                            # it after reconnect can repeatedly crash mysqld and
                            # trigger Docker's increasing restart backoff.
                            skip_query = connector.is_connection_error(error)
                            execution_error("original", error, **fields)
                            if skip_query:
                                raise _SkipQuery()
                            return
                        try:
                            mutated = connector.execute(conn, mutation.sql)
                        except Exception as error:
                            execution_error("mutated", error, original_result=original.to_dict(), **fields)
                            return
                        comparison = compare_results(original, mutated, candidate.contract,
                            numeric_tolerance=numeric_tolerance,
                            text_comparator=connector.text_comparator(
                                conn, mutation.original_sql, mutation.sql, original, mutated))
                        counts[comparison.status] += 1
                        record = {**fields, "status": comparison.status,
                                  "comparison": comparison.to_dict(),
                                  "original_result": original.to_dict(),
                                  "mutated_result": mutated.to_dict()}
                        if comparison.status == "failed":
                            try:
                                record["failure_diagnostics"] = record_comparison_failure(
                                    round_dir, target.name, candidate, comparison, original, mutated,
                                    query_index=query_index, candidate_index=candidate_index,
                                    connector=connector, connection=conn,
                                    numeric_tolerance=numeric_tolerance)
                            except Exception as error:
                                # Preserve the full mismatch in the normal results stream
                                # even if writing the dedicated report fails.
                                record["failure_report_error"] = {
                                    "type": type(error).__name__, "message": str(error)}
                        write(record)
                        # Collation/EXPLAIN probes may report an error as
                        # diagnostic data, so also guard a closed driver here.
                        if connector.connection_closed(conn):
                            recover_connection(ConnectionError("connection lost during comparison diagnostics"))

                    try:
                        for _ in process_candidates(statement, execute_candidate, mutator=mutator,
                                                   analyzer=analyzer, on_rejected=rejected,
                                                   skip_candidates=skip):
                            pass
                    except SessionRecoveryError:
                        raise
                    except ArtifactWriteError:
                        raise
                    except _SkipQuery:
                        counts["skipped_queries"] += 1
                        write({"status": "query_skipped", "query": query_index,
                               "reason": "original_connection_error", "last_candidate": candidate_index})
                        skip_query = False
                    except Exception as error:
                        counts["analysis_errors"] += 1
                        error_record("analysis_error", "mutation_or_propagation", error,
                                     query=query_index, original_sql=statement)
                    counts["completed_queries"] += 1
                    checkpoint()
                counts["round_status"] = "completed"
        except SessionRecoveryError as error:
            counts["recovery_errors"] += 1
            counts.update(round_status="aborted", abort_reason="session_recovery_failed")
            error_record("recovery_error", "connection_recovery", error)
        except ArtifactWriteError as error:
            counts["artifact_errors"] += 1
            counts.update(round_status="aborted", abort_reason="artifact_write_failed")
            write({"status": "artifact_error", "stage": "checkpoint",
                   "error": {"type": type(error).__name__, "message": str(error)}},
                  persist_checkpoint=False)
            raise
        except Exception as error:
            counts["setup_errors"] += 1
            counts.update(round_status="aborted", abort_reason="schema_or_session_failed")
            error_record("setup_error", "schema_or_session", error)
            raise
        finally:
            # A final write must not replace a preceding exception with a
            # second PermissionError and hide the actual failure.
            preceding_error = sys.exc_info()[0] is not None
            try:
                checkpoint()
            except ArtifactWriteError as error:
                if not counts["artifact_errors"]:
                    counts["artifact_errors"] += 1
                    counts.update(round_status="aborted", abort_reason="artifact_write_failed")
                    write({"status": "artifact_error", "stage": "checkpoint",
                           "error": {"type": type(error).__name__, "message": str(error)}},
                          persist_checkpoint=False)
                # The summary is a different file and may still be writable.
                try:
                    atomic_json(summary_path, counts)
                except ArtifactWriteError:
                    pass
                if not preceding_error:
                    raise
    return ExecutionSummary(**counts)
