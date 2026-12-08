"""Configure and start generation/execution rounds directly from this file."""

from __future__ import annotations

from pathlib import Path

from pipeline import run


# 修改这里的参数后，直接运行 python main.py。
PROJECT_DIR = Path(__file__).resolve().parent
RUN_CONFIG = {
    "dialect": "POLARDB",
    "db_config": {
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


def main() -> int:
    run(**DQL_CONFIG, **RUN_CONFIG)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
