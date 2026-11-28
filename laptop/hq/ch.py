"""ClickHouse Cloud access (COMMAND §14.1 table `events` = §13 schema + site). Reads always use FINAL."""
from __future__ import annotations

import threading

from . import config

COLS = ["site", "event_id", "ts", "node", "case_id", "kind", "payload", "source", "model_version", "version"]
# Same DDL the command centre uses (laptop/cc/globalsvc.py); ClickHouse Cloud turns it into SharedReplacingMergeTree.
DDL = ("CREATE TABLE IF NOT EXISTS events (site String, event_id String, ts DateTime64(3), node String, case_id String, kind String, "
       "payload String, source String, model_version String, version UInt64) ENGINE = ReplacingMergeTree(version) ORDER BY (site, event_id)")

_local = threading.local()


def client():
    """One clickhouse-connect client per thread (the HTTP client is not thread-safe)."""
    c = getattr(_local, "c", None)
    if c is None:
        import clickhouse_connect
        s = config.ch_settings()
        if not s["host"]:
            raise RuntimeError("CLICKHOUSE_HOST not set")
        c = clickhouse_connect.get_client(**s, connect_timeout=10, send_receive_timeout=60)
        _local.c = c
    return c


def ensure_table() -> None:
    client().command(DDL)


def insert(rows: list[dict]) -> int:
    if not rows:
        return 0
    from datetime import datetime, timezone
    data = [[r["site"], r["event_id"], datetime.fromtimestamp(r["ts"], tz=timezone.utc), r.get("node", ""), r.get("case_id", ""),
             r["kind"], r["payload"], r.get("source", ""), r.get("model_version", ""), int(r["version"])] for r in rows]
    for i in range(0, len(data), 5000):
        client().insert("events", data[i:i + 5000], column_names=COLS)
    return len(data)


def query(sql: str, params: dict | None = None) -> list[dict]:
    try:
        r = client().query(sql, parameters=params or {})
    except Exception:  # Cloud services idle and wake up slowly: retry once on a fresh client
        _local.c = None
        r = client().query(sql, parameters=params or {})
    return [dict(zip(r.column_names, row)) for row in r.result_rows]


def scalar(sql: str, params: dict | None = None):
    rows = client().query(sql, parameters=params or {}).result_rows
    return rows[0][0] if rows else None
