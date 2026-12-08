"""Best-effort Docker container recovery for database-backed pipeline runs."""

from __future__ import annotations

import json
import os
import re
import socket
import subprocess
import time


RECOVERABLE_CONNECTION_CODES = frozenset({0, 2003, 2006, 2013, 2055})


def is_recoverable_connection_error(exc: Exception) -> bool:
    """Return whether a DB-API error indicates a dead client/server session."""
    args = getattr(exc, "args", ())
    try:
        code = int(args[0]) if args else None
    except (TypeError, ValueError):
        code = None
    if code in RECOVERABLE_CONNECTION_CODES:
        return True
    message = str(exc).lower()
    return any(fragment in message for fragment in (
        "already closed",
        "connection refused",
        "connection reset",
        "connection lost",
        "lost connection",
        "cl064",
        "cl065",
        "not connected",
        "server has gone away",
        "socket",
    ))


def _container_name(db_config: dict | None) -> str | None:
    config = db_config or {}
    container = config.get("container_name") or config.get("container")
    if not container:
        return None
    value = str(container)
    if not re.fullmatch(r"[A-Za-z0-9_.-]+", value):
        raise ValueError(f"Invalid database container name: {container!r}")
    return value


def _docker_command(db_config: dict, *arguments: str) -> list[str]:
    container = _container_name(db_config)
    if not container:
        raise ValueError("Database container name is not configured")
    if os.name == "nt" and not db_config.get("docker_native"):
        distro = str(db_config.get("wsl_distro") or "Ubuntu-22.04")
        return ["wsl", "-d", distro, "--", "docker", *arguments, container]
    return ["docker", *arguments, container]


def _run_docker(db_config: dict, *arguments: str, timeout: float):
    return subprocess.run(
        _docker_command(db_config, *arguments),
        capture_output=True,
        text=True,
        timeout=timeout,
    )


def _container_state(db_config: dict, timeout: float) -> dict:
    """Read Docker state without failing recovery when inspect is unavailable."""
    try:
        result = _run_docker(db_config, "inspect", "--format", "{{json .State}}", timeout=timeout)
    except (OSError, subprocess.SubprocessError, ValueError):
        return {}
    if result.returncode != 0:
        return {}
    try:
        state = json.loads((result.stdout or "").strip())
    except (TypeError, ValueError):
        return {}
    return state if isinstance(state, dict) else {}


def _database_port(db_config: dict) -> int | None:
    port = db_config.get("port")
    if port is None:
        defaults = {
            "MYSQL": 13306,
            "MARIADB": 13307,
            "TIDB": 4000,
            "ALISQL": 33306,
            "VIRTUOSO": 1111,
            "POSTGRESQL": 5432,
            "DUCKDB": None,
            "SQLITE": None,
        }
        port = defaults.get(str(db_config.get("dialect", "")).upper())
    if port is None:
        return None
    return int(port)


def ensure_database_container(db_config: dict | None, timeout: float = 30.0) -> bool:
    """Start a configured database container and wait until its port is ready."""
    config = db_config or {}
    if config.get("container_recovery_enabled", True) is False:
        return False
    container = _container_name(config)
    if not container:
        return False

    timeout = float(config.get("container_recovery_timeout", timeout))
    state = _container_state(config, min(timeout, 5.0))
    if not state:
        raise RuntimeError(f"Cannot inspect database container {container}")
    if state.get("Paused"):
        raise RuntimeError(f"Database container {container} is paused")
    if state.get("Running") is not True and not state.get("Restarting"):
        result = _run_docker(config, "start", timeout=max(timeout, 5.0))
        if result.returncode != 0:
            # It may have entered Docker's automatic restart between inspect
            # and start. Never force-restart an already recovering server.
            current = _container_state(config, min(timeout, 5.0))
            if not (current.get("Running") or current.get("Restarting")):
                detail = (result.stderr or result.stdout).strip()
                raise RuntimeError(f"Failed to start database container {container}: {detail}")

    port = _database_port(config)
    if port is None:
        return True
    host = str(config.get("host") or "127.0.0.1")
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            with socket.create_connection((host, port), timeout=1):
                return True
        except OSError:
            time.sleep(0.5)
    raise RuntimeError(
        f"Database container {container} started, but {host}:{port} "
        f"did not become ready within {timeout:.0f}s"
    )


def get_container_diagnostics(db_config: dict | None, log_lines: int = 40) -> dict:
    """Return safe, bounded container state/log data for crash reports."""
    config = db_config or {}
    try:
        if not _container_name(config):
            return {}
    except ValueError:
        return {}
    diagnostics = {}
    state = _container_state(config, 5.0)
    if state:
        diagnostics.update({
            "container_status": "running" if state.get("Running") else "stopped",
            "container_exit_code": state.get("ExitCode"),
            "oom_killed": state.get("OOMKilled"),
            "started_at": state.get("StartedAt"),
            "finished_at": state.get("FinishedAt"),
            "container_error": state.get("Error"),
        })
    try:
        result = _run_docker(config, "logs", "--tail", str(max(1, int(log_lines))), timeout=5.0)
        logs = "\n".join(
            part.strip() for part in (result.stdout or "", result.stderr or "") if part.strip()
        )
        if logs:
            diagnostics["server_log_excerpt"] = logs[-12000:]
    except (OSError, subprocess.SubprocessError, ValueError):
        pass
    return diagnostics
