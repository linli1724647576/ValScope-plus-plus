# DMLScope

DMLScope is a DML fuzzing framework for generating original DML statements, mutating them, executing both versions on a target DBMS, and comparing the results to detect logic bugs, crashes, and behavioral inconsistencies.

In this repository, the root `main.py` calls `DMLScope.main.run()` directly with `DML_CONFIG` and the shared `db_config`. Use the root Python environment and install the root `requirements.txt`. The standalone CLI below remains available; see [integration notes](INTEGRATION.md) for the shared configuration and Python API.

## Environment Setup

### Python

Use Python 3.11 or newer (tested on Python 3.14.0). The project is pure Python, but several runtime drivers are required depending on the target database.

Recommended setup on Windows PowerShell:

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install sqlglot duckdb pymysql pymonetdb
```

Minimum package guidance:

- `sqlglot>=28.1.0,<29`: SQL parsing and rewriting (tested with `28.1.0`)
- `duckdb>=1.5.0,<2`: required for the `duckdb` dialect (tested with `1.5.0`)
- `PyMySQL>=1.1.2,<2`: required for MySQL-compatible dialects (tested with `1.1.2`)
- `pymonetdb>=1.9.0,<2`: required for the `monetdb` dialect (tested with `1.9.0`)

Pinned install command (recommended for reproducibility):

```powershell
pip install "sqlglot>=28.1.0,<29" "duckdb>=1.5.0,<2" "PyMySQL>=1.1.2,<2" "pymonetdb>=1.9.0,<2"
```

If you only plan to run DuckDB locally, this is sufficient:

```powershell
pip install "sqlglot>=28.1.0,<29" "duckdb>=1.5.0,<2"
```

### Database Backends

#### Oracle Free (WSL 2 + Docker)

For a local Oracle instance, see [`documents/oracle_wsl_docker.md`](./documents/oracle_wsl_docker.md).
The ready-to-run Compose definition is in [`docker/oracle`](./docker/oracle). It exposes
the `DMLSCOPE` service on `127.0.0.1:1521` and keeps data in a named Docker volume.
The Python thin driver can be installed with:

```powershell
pip install "oracledb>=4,<5"
```

#### DuckDB

DuckDB is the easiest backend to run because it uses a local database file and does not require a server.

No extra infrastructure is needed beyond the Python package:

```powershell
pip install "duckdb>=1.5.0,<2"
```

#### MySQL-Compatible Dialects

For `mysql`, `mariadb`, `oceanbase`, `percona`, `polardb`, and `tidb`, DMLScope connects through `pymysql` using the host/port/user/password values defined in [`init_env/core/dialect.py`](./init_env/core/dialect.py).

You must ensure that:

- the target server is already running
- the configured port is reachable from the machine running DMLScope
- the configured username/password is valid

#### MonetDB

MonetDB support expects:

- `pymonetdb` installed in Python
- a MonetDB container accessible through Docker
- WSL available on Windows, because the recovery logic invokes Docker through `wsl`

The recovery and admin flow also assumes a container name such as `monetdbtest`.

## How To Run

### Basic Command

Show all CLI options:

```powershell
python main.py --help
```

Run one DuckDB round:

```powershell
python main.py --dialect duckdb --round 1
```

Run one DuckDB round into a custom output directory:

```powershell
python main.py --dialect duckdb --round 1 --out-dir env-sql
```

Run for multiple hours with resume support:

```powershell
python main.py --dialect duckdb --round 1 --duration-hours 4 --resume
```

Run MonetDB with an explicit container name:

```powershell
python main.py --dialect monetdb --round 1 --mysql-container monetdbtest
```

Run an Oracle round after the WSL container is healthy (the Python process
needs the application password from `docker/oracle/.env`):

```powershell
$env:DMLSCOPE_ORACLE_PASSWORD = "<ORACLE_APP_PASSWORD>"
python -m pip install "oracledb>=4,<5"
python main.py --dialect oracle --round 1 --out-dir env-sql/oracle
```

Oracle uses the fixed `DMLSCOPE` service/schema; `--round` changes the output
directory and run metadata, not the Oracle service name. To verify only the
driver connection before starting a round:

```powershell
python -c "import sys; sys.path.insert(0, '..'); from DMLScope.init_env.utils.db_connect import connect_db; c=connect_db('oracle'); print(c.version); c.close()"
```

The `--mysql-container` flag is also used internally for restart and recovery of server-backed dialects.

### Useful Options

- `--dialect`: target database dialect, required
- `--round`: starting round number
- `--out-dir`: output root or explicit round directory
- `--duration-hours`: keep running rounds until the time budget is reached
- `--resume`: continue from the saved run state
- `--state-file`: custom path for the run state JSON file
- `--preprocess-join-types` / `--no-preprocess-join-types`: toggle SQL preprocessing before mutation and comparison
- `--restart-timeout-seconds`: restart timeout for crash recovery
- `--mysql-ready-timeout-seconds`: readiness timeout after restart

## Output Layout

Typical output paths:

- `env-sql/round-001/ddl.sql`
- `env-sql/round-001/dml.sql`
- `env-sql/round-001/ori-DML.sql`
- `env-sql/round-001/mut-DML.sql`
- `bug/round-001/`
- `<output-root>/run_state.json`

Bug and crash summaries are written under `bug/`, including:

- `bug/total_bug.log`
- `bug/total_crash.log`
- `bug/total_recovery.log`
