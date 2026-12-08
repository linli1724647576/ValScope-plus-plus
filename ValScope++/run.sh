#!/bin/sh
set -eu

project_dir=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
mode=dql
dialects='alisql cratedb duckdb mariadb monetdb mysql oceanbase percona polardb postgres sqlite tidb virtuoso vitess'
usage() {
    printf 'Usage: sh run.sh --dialect NAME\nAvailable dialects: %s\n' "$dialects"
}
case "$#:${1-}" in
    1:--help|1:-h) usage; exit 0 ;;
    2:--dialect) dialect=$2 ;;
    1:--dialect=*) dialect=${1#--dialect=} ;;
    *) usage >&2; exit 2 ;;
esac
dialect=$(printf '%s' "$dialect" | tr '[:upper:]' '[:lower:]')
[ "$dialect" != postgresql ] || dialect=postgres
case " $dialects " in
    *" $dialect "*) ;;
    *) usage >&2; exit 2 ;;
esac

# Only ports on the private Docker network are used.
port=3306
user=root
password=ValScopeTest123
database=
image=
set --
case "$dialect" in
    mysql|mariadb|percona|alisql)
        case "$dialect" in
            mysql) image=mysql:9.7.1 ;;
            mariadb) image=mariadb:12.3.2 ;;
            percona) image=percona/percona-server:8.4.11-11 ;;
            alisql) image=songhuaxiong/alisql:8.0.44-2 ;;
        esac
        set -- -e "MYSQL_ROOT_PASSWORD=$password" -e 'MYSQL_ROOT_HOST=%' "$image" ;;
    tidb)
        image=pingcap/tidb:v8.5.7; port=4000; password=
        set -- "$image" ;;
    oceanbase)
        image=valscope/oceanbase-ce:4.6.0.1-runner; port=2881; user=root@test; password=
        set -- --platform linux/amd64 --ulimit nofile=65536:65536 -e MODE=mini \
            -e OB_MEMORY_LIMIT=6G -e OB_SYSTEM_MEMORY=1G -e OB_DATAFILE_SIZE=5G -e OB_LOG_DISK_SIZE=5G "$image" ;;
    polardb)
        image=polardbx/polardb-x:v2.5.0_5.4.21-20260918; port=8527; user=polardbx_root; password='7kL9!pQa2m'
        set -- -e mem_size=4G -e cpu_cores=2 "$image" ;;
    postgres)
        image=postgres:17; port=5432; user=postgres; database=postgres
        set -- -e "POSTGRES_PASSWORD=$password" "$image" ;;
    monetdb)
        image=monetdb/monetdb:Jun2023; port=50000; user=monetdb; password=monetdb; database=mtdb
        set -- -e "MDB_DB_ADMIN_PASS=$password" -e "MDB_CREATE_DBS=$database" "$image" ;;
    cratedb)
        image=crate:6.4.2; port=5432; user=crate; password=; database=doc
        set -- -e CRATE_HEAP_SIZE=512m "$image" -Cdiscovery.type=single-node ;;
    virtuoso)
        image=openlink/virtuoso-opensource-7:7.2.14; port=1111; user=dba
        set -- -e "DBA_PASSWORD=$password" "$image" ;;
    vitess)
        image=vitess/vttestserver:v24.0.2-mysql80; port=15306; password=
        set -- -e PORT=15303 -e KEYSPACES=round1 -e NUM_SHARDS=1 -e MYSQL_BIND_HOST=0.0.0.0 "$image" ;;
    duckdb|sqlite) ;;
esac

docker info --format '{{.ServerVersion}}' >/dev/null
mkdir -p "$project_dir/generated_sql/$dialect"
output=$(mktemp -d "$project_dir/generated_sql/$dialect/run-XXXXXXXXXX")
run_id=$(basename "$output" | tr '[:upper:]' '[:lower:]')
prefix="valscope-$mode-$dialect-$run_id"
context=$(mktemp -d)
network=
server=
worker=
cleanup() {
    status=$?
    trap - EXIT HUP INT TERM
    [ -z "$worker" ] || docker rm -fv "$worker" >/dev/null || :
    if [ -n "$server" ]; then
        [ "$status" -eq 0 ] || docker logs --tail 30 "$server" >&2 || :
        docker rm -fv "$server" >/dev/null || :
    fi
    [ -z "$network" ] || docker network rm "$network" >/dev/null || :
    rm -f "$context/Dockerfile" "$context/requirements.txt"
    rmdir "$context"
    exit "$status"
}
trap cleanup EXIT
trap 'exit 129' HUP
trap 'exit 130' INT
trap 'exit 143' TERM

printf 'Run output: %s\n' "$output"
cp "$project_dir/requirements.txt" "$context/requirements.txt"
# The build context contains only the dependencies, regardless of archive size.
if [ -n "$image" ]; then
    echo 'FROM docker:28-cli AS cli' >"$context/Dockerfile"
else
    : >"$context/Dockerfile"
fi
cat >>"$context/Dockerfile" <<'DOCKERFILE'
FROM python:3.12-slim-bookworm
COPY requirements.txt /tmp/requirements.txt
RUN pip install --no-cache-dir -r /tmp/requirements.txt
DOCKERFILE
if [ -n "$image" ]; then
    echo 'COPY --from=cli /usr/local/bin/docker /usr/local/bin/docker' >>"$context/Dockerfile"
fi
if [ "$dialect" = virtuoso ]; then
    cat >>"$context/Dockerfile" <<'DOCKERFILE'
RUN apt-get update && apt-get install -y --no-install-recommends libvirtodbc0 unixodbc && rm -rf /var/lib/apt/lists/* && pip install --no-cache-dir pyodbc
DOCKERFILE
fi
runner=$(docker build --pull -q "$context")
if [ -n "$image" ]; then
    if [ "$dialect" = oceanbase ]; then
        # The official RPM build is available before a matching Docker Hub tag.
        docker build --platform linux/amd64 --pull -t "$image" - <<'OCEANBASE'
FROM oceanbase/oceanbase-ce:4.4.2.1-101000022026050611
ARG repo=https://mirrors.aliyun.com/oceanbase/community/stable/el/8/x86_64
ARG release=4.6.0.1-101000012026072714.el8.x86_64
RUN mkdir -p /tmp/ob-rpms \
    && for pkg in oceanbase-ce oceanbase-ce-libs; do curl -fLsS --retry 3 "$repo/$pkg-$release.rpm" -o "/tmp/ob-rpms/$pkg-$release.rpm" || exit 1; done \
    && obd mirror clone /tmp/ob-rpms/*.rpm \
    && sed -i '/^oceanbase-ce:/a\  version: 4.6.0.1' /root/templates/observer-template.yaml \
    && rm /tmp/ob-rpms/*.rpm
RUN printf '%s\n' 'root - nofile 65536' '* - nofile 65536' >/etc/security/limits.d/99-oceanbase.conf
OCEANBASE
    else
        docker pull "$image"
    fi
    network=$(docker network create "$prefix-net")
    server=$(docker create --network "$network" --network-alias db --name "$prefix-db" "$@")
    docker start "$server" >/dev/null
    # Recovery and MonetDB administration use the same local daemon as this script.
    endpoint=${DOCKER_HOST:-$(docker context inspect --format '{{.Endpoints.docker.Host}}')}
    case "$endpoint" in
        unix://*) socket=${endpoint#unix://} ;;
        *) echo 'A local Docker Unix socket is required for database management.' >&2; exit 1 ;;
    esac
    set -- --network "$network" -v "$socket:/var/run/docker.sock"
else
    set -- --network none
fi

worker=$(docker create --init "$@" --name "$prefix-app" \
    -v "$project_dir:/project" -w /project -e PYTHONUNBUFFERED=1 -e PYTHONDONTWRITEBYTECODE=1 \
    "$runner" python -c '
import sys
import time
from pathlib import Path
from contextlib import closing

dialect, server, port, user, password, database, output = sys.argv[1:]
output = Path(output)
config = {"container_recovery_enabled": bool(server)}
from main import DQL_CONFIG
from pipeline import run
from sql_generation.dialects.registry import get_dialect

if server:
    config.update(host="db", port=int(port), user=user, password=password,
                  database=database, container_name=server)
    if dialect == "monetdb":
        config["monetdb_database"] = database
    if dialect == "virtuoso":
        config["odbc_driver"] = str(next(Path("/usr/lib").rglob("virtodbc.so")))
    probe = dict(config, container_recovery_enabled=False)
    connector = get_dialect(dialect, probe)
    def connect():
        return connector.connect(probe, connect_database=False)
    query = "SELECT 1"
    deadline = time.monotonic() + 600
    while True:
        try:
            with closing(connect()) as conn, closing(conn.cursor()) as cursor:
                cursor.execute(query)
                cursor.fetchone()
            break
        except Exception as error:
            if time.monotonic() >= deadline:
                raise RuntimeError("Database readiness check failed") from error
            time.sleep(2)
settings = dict(DQL_CONFIG, output_dir=output, overwrite_rounds=False)
run(dialect=dialect, db_config=config, **settings)
' "$dialect" "$server" "$port" "$user" "$password" "$database" \
    "generated_sql/$dialect/$(basename "$output")")
docker start -a "$worker"
exit "$(docker inspect -f '{{.State.ExitCode}}' "$worker")"
