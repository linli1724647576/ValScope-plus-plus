"""Stateless helper for DBMSs that expose the MySQL wire protocol."""

from ..text_policy import resolve_mysql_text_policy


def connect_mysql_protocol(
    db_config: dict,
    *,
    connect_database: bool,
    autocommit: bool,
    purpose: str,
    default_port: int,
    default_user: str,
    default_password: str,
):
    import pymysql

    policy = resolve_mysql_text_policy(db_config)
    params = {
        "host": db_config.get("host", "127.0.0.1"),
        "port": int(db_config.get("port") or default_port),
        "user": db_config.get("user") or default_user,
        "password": default_password if db_config.get("password") is None else db_config.get("password"),
        "charset": policy.charset,
        "autocommit": autocommit,
        "connect_timeout": float(db_config.get("connect_timeout", 10)),
        "read_timeout": float(db_config.get("read_timeout", 100)),
        "write_timeout": float(db_config.get("write_timeout", 100)),
    }
    if policy.collation:
        params["collation"] = policy.collation
    if connect_database:
        params["database"] = db_config["database"]
    if purpose == "metadata":
        params["cursorclass"] = pymysql.cursors.DictCursor
    return pymysql.connect(**params)
