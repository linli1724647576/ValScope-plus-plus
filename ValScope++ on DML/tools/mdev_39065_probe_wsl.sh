#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="${ROOT_DIR:-/tmp/mdev-39065-10.6}"
PKG_DIR="$ROOT_DIR/pkg"
EXTRACT_DIR="$ROOT_DIR/extract"
DATA_DIR="$ROOT_DIR/data"
SOCKET_PATH="$ROOT_DIR/mysqld.sock"
PID_PATH="$ROOT_DIR/mysqld.pid"
ERR_PATH="$ROOT_DIR/mysqld.err"
OUT_PATH="$ROOT_DIR/mysql.out"
PORT="${PORT:-3406}"
SQL_FILE="${1:-$(dirname "$0")/../documents/mariadb_mdev_39065_repro.sql}"

MYSQLD="$EXTRACT_DIR/usr/sbin/mariadbd"
MYSQL_CLIENT="${MYSQL_CLIENT:-mysql}"
MYSQL_INSTALL_DB="$EXTRACT_DIR/usr/bin/mariadb-install-db"

cleanup() {
  if [[ -S "$SOCKET_PATH" ]]; then
    "$MYSQL_CLIENT" --protocol=socket --socket="$SOCKET_PATH" -uroot -e "shutdown" >/dev/null 2>&1 || true
  fi
}

trap cleanup EXIT

rm -rf "$ROOT_DIR"
mkdir -p "$PKG_DIR" "$EXTRACT_DIR"

pushd "$PKG_DIR" >/dev/null
apt download mariadb-server-core-10.6 mariadb-client-core-10.6 mariadb-common liburing2 libsnappy1v5 >/dev/null
for pkg in ./*.deb; do
  dpkg-deb -x "$pkg" "$EXTRACT_DIR"
done
popd >/dev/null

export LD_LIBRARY_PATH="$EXTRACT_DIR/usr/lib/x86_64-linux-gnu${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
export PATH="$EXTRACT_DIR/usr/bin:$PATH"

mkdir -p "$DATA_DIR"
"$MYSQL_INSTALL_DB" \
  --no-defaults \
  --basedir="$EXTRACT_DIR/usr" \
  --datadir="$DATA_DIR" \
  --auth-root-authentication-method=normal \
  --skip-test-db \
  --user=root

"$MYSQLD" \
  --no-defaults \
  --user=root \
  --basedir="$EXTRACT_DIR/usr" \
  --datadir="$DATA_DIR" \
  --socket="$SOCKET_PATH" \
  --pid-file="$PID_PATH" \
  --log-error="$ERR_PATH" \
  --port="$PORT" \
  --bind-address=127.0.0.1 \
  --skip-networking=0 \
  --lc-messages-dir="$EXTRACT_DIR/usr/share/mysql" \
  >/dev/null 2>&1 &

for _ in $(seq 1 60); do
  if "$MYSQL_CLIENT" --protocol=socket --socket="$SOCKET_PATH" -uroot -e "SELECT VERSION();" >/dev/null 2>&1; then
    break
  fi
  sleep 1
done

"$MYSQL_CLIENT" --protocol=socket --socket="$SOCKET_PATH" -uroot < "$SQL_FILE" | tee "$OUT_PATH"

orig_remaining="$(awk '$1 == "orig_remaining" { print $2 }' "$OUT_PATH" | tail -n 1)"
mut_remaining="$(awk '$1 == "mut_remaining" { print $2 }' "$OUT_PATH" | tail -n 1)"

echo
echo "Parsed result:"
echo "  orig_remaining=$orig_remaining"
echo "  mut_remaining=$mut_remaining"

if [[ "$orig_remaining" == "0" && "$mut_remaining" == "1" ]]; then
  echo "  status=BUG_REPRODUCED"
elif [[ "$orig_remaining" == "0" && "$mut_remaining" == "0" ]]; then
  echo "  status=NO_BUG"
else
  echo "  status=UNEXPECTED_OUTPUT"
fi
