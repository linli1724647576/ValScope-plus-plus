"""Control generation rounds and optional database mutation checks."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import re
import shutil
import time

from sql_generation.configurable_sql import YamlSqlGenerator
from .execution_stage import ExecutionSummary, execute_round


@dataclass(frozen=True)
class PipelineResult:
    round_dir: Path
    query_paths: tuple[Path, ...]
    generated_queries: int
    execution: ExecutionSummary | None = None


@dataclass(frozen=True)
class RunResult:
    completed_rounds: int
    generated_queries: int
    passed: int = 0
    failed: int = 0
    rejected: int = 0
    incomparable: int = 0
    execution_errors: int = 0
    analysis_errors: int = 0
    aborted_rounds: int = 0


def _read_selects(path: Path) -> list[str]:
    queries = []
    for line in path.read_text(encoding="utf-8").splitlines():
        value = line.strip()
        if value and value.lstrip("(").upper().startswith(("SELECT", "WITH", "VALUES")):
            queries.append(value)
    return queries


def _create_round_directory(base: Path) -> Path:
    """Reserve the next round directory without overwriting existing outputs."""
    base.mkdir(parents=True, exist_ok=True)
    existing_rounds = []
    for entry in base.iterdir():
        match = re.fullmatch(r"round([0-9]+)", entry.name, re.IGNORECASE)
        if match:
            existing_rounds.append(int(match.group(1)))
    round_number = max(existing_rounds, default=0) + 1
    while True:
        round_dir = base / f"round{round_number}"
        try:
            round_dir.mkdir()
        except FileExistsError:
            round_number += 1
        else:
            return round_dir


def _reset_round_directories(base: Path) -> None:
    """Remove previous roundN outputs within the explicitly configured root."""
    base = base.resolve()
    base.mkdir(parents=True, exist_ok=True)
    rounds = [entry for entry in base.iterdir()
              if re.fullmatch(r"round[0-9]+", entry.name, re.IGNORECASE)]
    # Validate every target before deleting any previous output.
    for entry in rounds:
        if (entry.is_symlink() or getattr(entry, "is_junction", lambda: False)()
                or entry.resolve().parent != base):
            raise ValueError(f"Cannot reset round path outside the output root: {entry}")
    for entry in rounds:
        if entry.is_dir():
            shutil.rmtree(entry)
        else:
            entry.unlink()


def run_once(*, dialect: str = "MYSQL", db_config: dict | None = None,
             output_dir: str | Path = "generated_sql", num_queries: int = 100,
             grammar_path: str | Path = "grammars/logic_pushdown.yaml",
             execute: bool = False, numeric_tolerance=0) -> PipelineResult:
    """Generate one round and optionally execute its mutation checks."""
    if not Path(grammar_path).is_file():
        raise FileNotFoundError(f"YAML grammar file not found: {grammar_path}")
    round_dir = _create_round_directory(Path(output_dir))
    round_db_config = dict(db_config or {})
    round_db_config["database"] = round_dir.name
    generator = YamlSqlGenerator(dialect=dialect, db_config=round_db_config,
                                 grammar_path=str(grammar_path))
    queries_path = generator.generate(round_dir, num_queries=num_queries,
                                      database_name=round_dir.name)
    execution = execute_round(round_dir, dialect=dialect, db_config=round_db_config,
                              numeric_tolerance=numeric_tolerance) if execute else None
    return PipelineResult(round_dir=round_dir, query_paths=(queries_path,), execution=execution,
                          generated_queries=len(_read_selects(queries_path)))


def run(*, dialect: str = "MYSQL", db_config: dict | None = None,
        output_dir: str | Path = "generated_sql", num_queries: int = 100,
        grammar_path: str | Path = "grammars/logic_pushdown.yaml",
        run_hours: float = 0.0, execute: bool = False, numeric_tolerance=0,
        overwrite_rounds: bool = False) -> RunResult:
    """Run sequential rounds, optionally replacing previous roundN outputs."""
    if run_hours < 0:
        raise ValueError("run_hours must be non-negative")
    if overwrite_rounds:
        if not Path(grammar_path).is_file():
            raise FileNotFoundError(f"YAML grammar file not found: {grammar_path}")
        _reset_round_directories(Path(output_dir))
    deadline = time.monotonic() + run_hours * 3600
    round_number = 0
    completed_rounds = aborted_rounds = 0
    generated_queries = 0
    totals = dict(passed=0, failed=0, rejected=0, incomparable=0, execution_errors=0, analysis_errors=0)
    while True:
        round_number += 1
        result = run_once(
            dialect=dialect,
            db_config=db_config,
            output_dir=output_dir,
            num_queries=num_queries,
            grammar_path=grammar_path,
            execute=execute,
            numeric_tolerance=numeric_tolerance,
        )
        generated_queries += result.generated_queries
        if result.execution is not None:
            for key in totals:
                totals[key] += getattr(result.execution, key)
        if result.execution is not None and result.execution.round_status == "aborted":
            aborted_rounds += 1
        else:
            completed_rounds += 1
        print(
            f"round={result.round_dir.name[5:]} generated={','.join(str(path) for path in result.query_paths)} "
            f"generated_queries={result.generated_queries}",
            flush=True,
        )
        if result.execution is not None:
            print(" ".join(f"{key}={getattr(result.execution, key)}" for key in totals), flush=True)
            summary = result.execution
            print(f"started_queries={summary.queries} completed_queries={summary.completed_queries} "
                  f"total_queries={summary.total_queries} candidates={summary.candidates} "
                  f"round_status={summary.round_status} recovery_errors={summary.recovery_errors} "
                  f"skipped_queries={summary.skipped_queries} "
                  f"abort_reason={summary.abort_reason or 'none'}", flush=True)
        if run_hours <= 0 or time.monotonic() >= deadline:
            break
    if run_hours > 0:
        print(
            f"completed_rounds={completed_rounds} aborted_rounds={aborted_rounds} generated_queries={generated_queries}",
            flush=True,
        )
    return RunResult(completed_rounds=completed_rounds, aborted_rounds=aborted_rounds,
                     generated_queries=generated_queries, **totals)
