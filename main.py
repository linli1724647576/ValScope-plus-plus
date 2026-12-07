"""Configure and start generation/execution rounds directly from this file."""

from __future__ import annotations

from pathlib import Path

from pipeline import run


# 修改这里的参数后，直接运行 python main.py。
PROJECT_DIR = Path(__file__).resolve().parent
RUN_CONFIG = {
    "sql_type": "dql",  # dql：当前 SELECT 流程；dml：独立运行 DMLScope。
    "dialect": "POLARDB",
    "db_config": {  # DQL 和 DML 共用的数据库连接、容器恢复配置。
        "host": "127.0.0.1",
        "port": 8527,
        "user": "polardbx_root",
        "password": "123456",
        "database": "test",
        "container_name": "polardbtest",
        "wsl_distro": "Ubuntu-22.04",
        "container_recovery_enabled": True,
        "container_recovery_timeout": 600,
        "container_ready_timeout": 600,
    },
}

# 仅用于 DQL（SELECT）的参数。
DQL_CONFIG = {
    "output_dir": PROJECT_DIR / "generated_sql",
    "overwrite_rounds": True,  # 覆盖旧轮次，从 round1 开始。
    "num_queries": 1000,
    "grammar_path": PROJECT_DIR / "grammars" / "logic_pushdown.yaml",
    "run_hours": 24,  # 0 表示只运行一轮；到时完成当前轮再停止。
    "execute": True,  # False 表示只生成。
    "numeric_tolerance": 1e-4,
}

# 仅用于 DMLScope 的参数；目前固定每轮 1000 条，运行生成、执行和比较完整流程。
DML_CONFIG = {
    "output_dir": PROJECT_DIR / "generated_sql" / "dml",
    "run_hours": 24,  # 0 表示只运行一轮。
    "start_round": 1,
    "resume": False,  # True 从此输出目录的运行状态继续；False 清理后重新开始。
    "preprocess_join_types": True,
}


def main() -> int:
    config = dict(RUN_CONFIG)
    sql_type = str(config.pop("sql_type", "dql")).strip().lower()
    if sql_type == "dml":
        from DMLScope.main import run as run_dml

        run_dml(**{**DML_CONFIG, **config})
        return 0
    if sql_type != "dql":
        raise ValueError(f"sql_type must be 'dql' or 'dml', got {sql_type!r}")
    run(**{**DQL_CONFIG, **config})
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
