"""HQ state: SQLite laptop/hq/data/hq.sqlite (GLOBAL §3). Tables proposal, risk_zone, audit_item, doc (+ run_log, kv)."""
from __future__ import annotations

import json
import sqlite3
import threading
import time
import uuid

from . import config

SCHEMA = """
CREATE TABLE IF NOT EXISTS proposal (id TEXT PRIMARY KEY, run_id TEXT, type TEXT, post TEXT, args TEXT, rationale TEXT, confidence REAL,
  sources TEXT, status TEXT, created_ts REAL, decided_ts REAL, rank INTEGER);
CREATE TABLE IF NOT EXISTS risk_zone (id TEXT PRIMARY KEY, proposal_id TEXT, polygon TEXT, hazard TEXT, level TEXT, outlook TEXT, rationale TEXT,
  sources TEXT, confidence REAL, status TEXT, created_ts REAL, decided_ts REAL);
CREATE TABLE IF NOT EXISTS audit_item (id TEXT PRIMARY KEY, decision_id TEXT UNIQUE, post TEXT, case_id TEXT, decision_ts REAL, model_version TEXT,
  simulated INTEGER, input TEXT, edge_calls TEXT, neon_calls TEXT, agree INTEGER, flags TEXT, status TEXT, verdict TEXT,
  corrected_calls TEXT, created_ts REAL, reviewed_ts REAL, exported TEXT);
CREATE TABLE IF NOT EXISTS doc (id TEXT PRIMARY KEY, title TEXT, publisher TEXT, url TEXT, fetched_ts REAL, kind TEXT, mime TEXT, path TEXT,
  text TEXT, meta TEXT, simulated INTEGER DEFAULT 0, active INTEGER DEFAULT 1);
CREATE TABLE IF NOT EXISTS run_log (id TEXT PRIMARY KEY, kind TEXT, ts REAL, latency_ms INTEGER, ok INTEGER, request TEXT, response TEXT, note TEXT);
CREATE TABLE IF NOT EXISTS kv (k TEXT PRIMARY KEY, v TEXT);
"""

_lock = threading.RLock()
_conn: sqlite3.Connection | None = None


def conn() -> sqlite3.Connection:
    global _conn
    with _lock:
        if _conn is None:
            config.DATA.mkdir(parents=True, exist_ok=True)
            _conn = sqlite3.connect(config.DB_PATH, check_same_thread=False, isolation_level=None)
            _conn.row_factory = sqlite3.Row
            _conn.executescript(SCHEMA)
        return _conn


def ex(sql: str, args=()) -> None:
    with _lock:
        conn().execute(sql, args)


def rows(sql: str, args=()) -> list[dict]:
    with _lock:
        return [dict(r) for r in conn().execute(sql, args).fetchall()]


def one(sql: str, args=()) -> dict | None:
    r = rows(sql, args)
    return r[0] if r else None


def new_id(prefix: str) -> str:
    return prefix + uuid.uuid4().hex[:10]


def kv_get(k: str, default=None):
    r = one("SELECT v FROM kv WHERE k=?", (k,))
    return json.loads(r["v"]) if r else default


def kv_set(k: str, v) -> None:
    ex("INSERT INTO kv(k,v) VALUES(?,?) ON CONFLICT(k) DO UPDATE SET v=excluded.v", (k, json.dumps(v)))


def log_run(kind: str, latency_ms: int, ok: bool, request, response, note: str = "") -> str:
    rid = new_id("run-")
    ex("INSERT INTO run_log VALUES(?,?,?,?,?,?,?,?)", (rid, kind, time.time(), latency_ms, int(ok), json.dumps(request, default=str)[:200000],
                                                    json.dumps(response, default=str)[:200000], note))
    return rid
