"""Atomic round progress with input and artifact checks before resuming."""

import hashlib
import json
import os
from pathlib import Path
import tempfile
import time


class ArtifactWriteError(OSError):
    """Progress storage failed; never classify it as SQL analysis or setup."""


def fingerprint(schema_path, queries_path, dialect, tolerance):
    return {"schema": hashlib.sha256(schema_path.read_bytes()).hexdigest(),
            "queries": hashlib.sha256(queries_path.read_bytes()).hexdigest(),
            "dialect": dialect, "numeric_tolerance": str(tolerance.normalize())}


def atomic_json(path, value):
    path = Path(path)
    payload = json.dumps(value, ensure_ascii=False, indent=2) + "\n"
    temporary = None
    try:
        # Keep the temporary file beside the target for atomic replacement,
        # but give each write its own name to avoid shared .tmp collisions.
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent,
                                         prefix=path.name + ".", suffix=".tmp", delete=False) as stream:
            temporary = Path(stream.name)
            stream.write(payload)
        # Windows readers/scanners can briefly deny delete-sharing on either
        # file. Retry replacement without truncating the last valid JSON.
        for attempt in range(10):
            try:
                os.replace(temporary, path)
                return
            except OSError as error:
                if getattr(error, "winerror", None) not in (5, 32, 33) or attempt == 9:
                    raise
                time.sleep(min(0.02 * 2**attempt, 0.25))
    except OSError as error:
        raise ArtifactWriteError(f"Cannot atomically write {path}: {error}") from error
    finally:
        if temporary is not None:
            try:
                temporary.unlink(missing_ok=True)
            except OSError:
                pass  # Cleanup must not mask the write error.


def load_checkpoint(round_dir, expected):
    saved = json.loads((round_dir / "execution_checkpoint.json").read_text(encoding="utf-8"))
    if saved["fingerprint"] != expected:
        raise ValueError("Cannot resume: SQL inputs, dialect or numeric tolerance changed")
    if saved["summary"]["round_status"] != "aborted":
        raise ValueError("Can only resume an aborted round; completed or active rounds cannot be resumed")
    if saved["summary"]["setup_errors"]:
        raise ValueError("Cannot resume a round with incomplete schema/session setup")
    for name, size in saved["artifact_sizes"].items():
        path = round_dir / name
        if not path.is_file() or path.stat().st_size != size:
            raise ValueError(f"Cannot resume: artifact changed since checkpoint: {name}")
    return saved
