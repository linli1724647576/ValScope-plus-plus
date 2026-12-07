import argparse
import sys
import time
from pathlib import Path

def _root_dir() -> Path:
    return Path(__file__).resolve().parents[1]


ROOT = _root_dir()
if str(ROOT.parent) not in sys.path:
    sys.path.insert(0, str(ROOT.parent))

from DMLScope.init_env.utils.db_connect import reset_duckdb_database, resolve_round_database
from DMLScope.init_env.utils.sql_executor import execute_sql_files
from DMLScope.mutate_DML.approx_mutation import ApproximateMutator
from DMLScope.mutate_DML.result_compare import (
    _compare_pair_once,
    _compare_pair_with_timeout,
    _is_exec_error,
)
from DMLScope.mutate_DML.sql_stream import split_sql_stream


def _round_dir(root: Path, round_num: int) -> Path:
    return root / "env-sql" / f"round-{round_num:03d}"


def _collect_pairs(
    ori_path: Path,
    *,
    dialect: str,
    pair_limit: int,
    stmt_limit: int,
    preprocess_join_types: bool,
) -> list[tuple[str, str, str | None]]:
    mutator = ApproximateMutator(
        dialect=dialect,
        preprocess_join_types=preprocess_join_types,
    )
    pairs: list[tuple[str, str, str | None]] = []
    with ori_path.open("r", encoding="utf-8") as f:
        for stmt_idx, stmt in enumerate(split_sql_stream(f), 1):
            stripped = mutator.preprocess_statement(stmt)
            for item in mutator.mutate_preprocessed_statement(stripped):
                pairs.append((stripped, item.mutated, item.mode))
                if len(pairs) >= pair_limit:
                    return pairs
            if stmt_idx >= stmt_limit:
                break
    return pairs


def _summarize_times(
    label: str,
    elapsed_times: list[float],
    *,
    exec_errors: int,
    mismatches: int,
    timeouts: int,
    crashes: int,
) -> None:
    total = sum(elapsed_times)
    count = len(elapsed_times)
    avg_ms = (total / count) * 1000 if count else 0.0
    max_ms = max(elapsed_times) * 1000 if elapsed_times else 0.0
    pair_per_s = count / total if total > 0 else 0.0
    print(
        f"{label}: "
        f"pairs={count} total_s={total:.3f} pair_per_s={pair_per_s:.3f} "
        f"avg_ms={avg_ms:.1f} max_ms={max_ms:.1f} "
        f"exec_errors={exec_errors} mismatches={mismatches} "
        f"timeouts={timeouts} crashes={crashes}"
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="Benchmark current DML execution/compare rate.")
    parser.add_argument("--dialect", default="duckdb")
    parser.add_argument("--round", type=int, default=10)
    parser.add_argument("--pair-limit", type=int, default=30)
    parser.add_argument("--stmt-limit", type=int, default=10)
    parser.add_argument("--timeout", type=float, default=30.0)
    parser.add_argument(
        "--preprocess-join-types",
        action=argparse.BooleanOptionalAction,
        default=False,
    )
    args = parser.parse_args()

    root = _root_dir()
    round_dir = _round_dir(root, args.round)
    ddl_path = round_dir / "ddl.sql"
    dml_path = round_dir / "dml.sql"
    ori_path = round_dir / "ori-DML.sql"

    if not ddl_path.exists() or not dml_path.exists() or not ori_path.exists():
        raise FileNotFoundError(f"Missing benchmark inputs under {round_dir}")

    if args.dialect == "duckdb":
        bench_db = root / "runtime" / f"bench_round_{args.round:03d}.db"
        reset_duckdb_database(str(bench_db))
        database = str(bench_db)
    else:
        database = resolve_round_database(args.dialect, round_num=args.round, out_dir=str(round_dir))

    start = time.perf_counter()
    summary = execute_sql_files(
        args.dialect,
        [str(ddl_path), str(dml_path)],
        database=database,
        raise_on_error=False,
    )
    exec_elapsed = time.perf_counter() - start
    exec_total = summary["success"] + summary["failed"]
    print(
        "setup: "
        f"stmts={exec_total} total_s={exec_elapsed:.3f} "
        f"stmt_per_s={(exec_total / exec_elapsed) if exec_elapsed else 0.0:.3f} "
        f"success={summary['success']} failed={summary['failed']}"
    )

    pairs = _collect_pairs(
        ori_path,
        dialect=args.dialect,
        pair_limit=args.pair_limit,
        stmt_limit=args.stmt_limit,
        preprocess_join_types=args.preprocess_join_types,
    )
    print(f"sample: stmt_limit={args.stmt_limit} pair_limit={args.pair_limit} collected_pairs={len(pairs)}")

    timeout_elapsed: list[float] = []
    timeout_exec_errors = 0
    timeout_mismatches = 0
    timeout_timeouts = 0
    timeout_crashes = 0
    for original_sql, mutated_sql, mode in pairs:
        t0 = time.perf_counter()
        result = _compare_pair_with_timeout(
            dialect=args.dialect,
            db_name=database,
            original_sql=original_sql,
            mutated_sql=mutated_sql,
            mode=mode,
            compare_basis="matched_rows",
            timeout_s=args.timeout,
        )
        timeout_elapsed.append(time.perf_counter() - t0)
        if _is_exec_error(result.result.detail):
            timeout_exec_errors += 1
        elif not result.result.ok:
            timeout_mismatches += 1
        if result.timed_out:
            timeout_timeouts += 1
        if result.crashed:
            timeout_crashes += 1
    _summarize_times(
        "compare_timeout_path",
        timeout_elapsed,
        exec_errors=timeout_exec_errors,
        mismatches=timeout_mismatches,
        timeouts=timeout_timeouts,
        crashes=timeout_crashes,
    )

    direct_elapsed: list[float] = []
    direct_exec_errors = 0
    direct_mismatches = 0
    direct_timeouts = 0
    direct_crashes = 0
    for original_sql, mutated_sql, mode in pairs:
        t0 = time.perf_counter()
        result = _compare_pair_once(
            dialect=args.dialect,
            db_name=database,
            original_sql=original_sql,
            mutated_sql=mutated_sql,
            mode=mode,
            compare_basis="matched_rows",
        )
        direct_elapsed.append(time.perf_counter() - t0)
        if _is_exec_error(result.result.detail):
            direct_exec_errors += 1
        elif not result.result.ok:
            direct_mismatches += 1
        if result.timed_out:
            direct_timeouts += 1
        if result.crashed:
            direct_crashes += 1
    _summarize_times(
        "compare_direct_path",
        direct_elapsed,
        exec_errors=direct_exec_errors,
        mismatches=direct_mismatches,
        timeouts=direct_timeouts,
        crashes=direct_crashes,
    )

    if args.dialect == "duckdb":
        reset_duckdb_database(database)


if __name__ == "__main__":
    main()
