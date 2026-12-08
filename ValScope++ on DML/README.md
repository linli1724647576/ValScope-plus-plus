# ValScope++ on DML

ValScope++ on DML tests INSERT, UPDATE, and DELETE statements. It builds a test database, generates original and mutated statements, and compares the effects of executing each pair to detect logic bugs.

Database settings are defined in [the dialect configuration](init_env/core/dialect.py). OceanBase, PostgreSQL, and Oracle connection settings can be supplied through environment variables with the prefix `VALSCOPE_DML_`.

## How to run

From this directory in a POSIX shell (Linux or WSL), with a running local Docker Engine and internet access for the first image build, use

```sh
sh run.sh --dialect duckdb
```

Available dialects: duckdb, mariadb, monetdb, mysql, oceanbase, oracle, percona, polardb, postgres, tidb. On Windows, run the command inside a WSL shell with Docker access.

The shell script builds the Python runner image and installs its dependencies inside the image. For server dialects it pulls the selected database image, creates a private Docker network and a new database container, and waits for a SQL query to succeed. The runner uses the local Docker socket for database recovery and administration. Embedded databases run inside the runner container. At exit the script removes the run containers and network. Results are saved under `generated_sql/<dialect>/<run-id>/`. The DML run executes one round and writes SQL files to `rounds/` and findings to `bug/` within the run directory.

## DML Bug Reports

### DuckDB

| ID | Issue ID | Status | Found by |
| --- | --- | --- | --- |
| 1 | [21609](https://github.com/duckdb/duckdb/issues/21609) | fixed | **ValScope++** |

### MySQL

| ID | Issue ID | Status | Found by |
| --- | --- | --- | --- |
| 1 | [120047](https://bugs.mysql.com/bug.php?id=120047) | confirmed | **ValScope++** |
| 2 | [120056](https://bugs.mysql.com/bug.php?id=120056) | confirmed | **ValScope++** |
| 3 | [120057](https://bugs.mysql.com/bug.php?id=120057) | confirmed | **ValScope++** |
| 4 | [120058](https://bugs.mysql.com/bug.php?id=120058) | confirmed | **ValScope++** |
| 5 | [120203](https://bugs.mysql.com/bug.php?id=120203) | confirmed | **ValScope++** |

### MariaDB

| ID | Issue ID | Status | Found by |
| --- | --- | --- | --- |
| 1 | [MDEV-39065](https://jira.mariadb.org/browse/MDEV-39065) | confirmed | **ValScope++** |
| 2 | [MDEV-39097](https://jira.mariadb.org/browse/MDEV-39097) | confirmed | **ValScope++** |
| 3 | [MDEV-39144](https://jira.mariadb.org/browse/MDEV-39144) | confirmed | **ValScope++** |

### Percona

| ID | Issue ID | Status | Found by |
| --- | --- | --- | --- |
| 1 | [PS-10877](https://perconadev.atlassian.net/browse/PS-10877) | confirmed | **ValScope++** |
| 2 | [PS-10878](https://perconadev.atlassian.net/browse/PS-10878) | confirmed | **ValScope++** |
| 3 | [PS-10879](https://perconadev.atlassian.net/browse/PS-10879) | confirmed | **ValScope++** |
| 4 | [PS-10906](https://perconadev.atlassian.net/browse/PS-10906) | confirmed | **ValScope++** |
| 5 | [PS-11008](https://perconadev.atlassian.net/browse/PS-11008) | confirmed | **ValScope++** |

### PolarDB

| ID | Issue ID | Status | Found by |
| --- | --- | --- | --- |
| 1 | [304](https://github.com/polardb/polardbx-sql/issues/304) | confirmed | **ValScope++** |

### TiDB

| ID | Issue ID | Status | Found by |
| --- | --- | --- | --- |
| 1 | [67018](https://github.com/pingcap/tidb/issues/67018) | confirmed | **ValScope++** |
| 2 | [67019](https://github.com/pingcap/tidb/issues/67019) | confirmed | **ValScope++** |
