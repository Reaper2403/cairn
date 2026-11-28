"""Case store (COMMAND §6, SQLite) with an in-memory write-through cache, plus the chDB event log (§13)."""
from __future__ import annotations

import json
import queue
import sqlite3
import threading
import time
import uuid
from concurrent.futures import Future
from pathlib import Path

# table -> (primary key, columns, json columns). Keys not listed go into the `extra` json column.
TABLES = {
    "cases": ("case_id", ["case_id", "channel", "node", "priority", "reason", "needs_human", "autopilot", "owner", "state", "facts",
                          "watch", "beacon", "open_question", "questions_10min", "last_checkin_ts", "next_checkin_ts",
                          "missed_checkins", "quiet_until_ts", "created_ts", "updated_ts"],
              {"facts", "watch", "beacon", "open_question"}),
    "team": ("team_id", ["team_id", "node", "status", "task_id", "simulated"], set()),
    "task": ("task_id", ["task_id", "team_id", "case_id", "brief", "priority", "status", "ts"], set()),
    "decision": ("decision_id", ["decision_id", "case_id", "event", "input", "raw_output", "calls", "source", "model_version",
                                 "latency_ms", "validator", "executed", "out_msg_id", "ts"], {"event", "input", "calls", "validator", "executed"}),
    "approval": ("approval_id", ["approval_id", "decision_id", "case_id", "call", "status", "by", "ts"], {"call"}),
    "official_update": ("update_id", ["update_id", "text", "source_url", "fetched_ts", "status", "expires_ts"], set()),
    "alert": ("alert_id", ["alert_id", "case_id", "kind", "reason", "ts", "acked", "last_alert_ts"], set()),
    "judge": ("code", ["code", "id4", "ts"], set()),
    "kv": ("k", ["k", "v"], set()),
}
BOOL_COLS = {"needs_human", "autopilot", "simulated", "acked"}


def new_id(prefix: str = "") -> str:
    return prefix + uuid.uuid4().hex[:12]


class Store:
    def __init__(self, path: Path | str):
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(str(path), check_same_thread=False, isolation_level=None)
        self.db.execute("PRAGMA journal_mode=WAL")
        self.lock = threading.RLock()
        self.mem: dict[str, dict[str, dict]] = {}
        for t, (pk, cols, _) in TABLES.items():
            defs = ", ".join(f'"{c}" {"TEXT PRIMARY KEY" if c == pk else ""}' for c in cols)
            self.db.execute(f'CREATE TABLE IF NOT EXISTS "{t}" ({defs}, extra TEXT)')
            have = {r[1] for r in self.db.execute(f'PRAGMA table_info("{t}")')}
            for c in cols:
                if c not in have:
                    self.db.execute(f'ALTER TABLE "{t}" ADD COLUMN "{c}"')
            self.mem[t] = {r[pk]: r for r in self._load(t)}

    def _load(self, t):
        pk, cols, jcols = TABLES[t]
        cur = self.db.execute(f'SELECT {", ".join(chr(34) + c + chr(34) for c in cols)}, extra FROM "{t}"')
        for row in cur.fetchall():
            d = {}
            for c, v in zip(cols, row[:-1]):
                if c in jcols and v is not None:
                    v = json.loads(v)
                if c in BOOL_COLS and v is not None:
                    v = bool(v)
                d[c] = v
            d.update(json.loads(row[-1] or "{}"))
            yield d

    # generic
    def put(self, t: str, row: dict) -> dict:
        pk, cols, jcols = TABLES[t]
        with self.lock:
            self.mem[t][row[pk]] = row
            vals = []
            for c in cols:
                v = row.get(c)
                if c in jcols and v is not None:
                    v = json.dumps(v)
                if isinstance(v, bool):
                    v = int(v)
                vals.append(v)
            extra = json.dumps({k: v for k, v in row.items() if k not in cols}, default=str)
            ph = ", ".join("?" * (len(cols) + 1))
            self.db.execute(f'INSERT OR REPLACE INTO "{t}" ({", ".join(chr(34) + c + chr(34) for c in cols)}, extra) VALUES ({ph})', vals + [extra])
        return row

    def get(self, t: str, key) -> dict | None:
        return self.mem[t].get(key)

    def all(self, t: str) -> list[dict]:
        return list(self.mem[t].values())

    def delete(self, t: str, key):
        pk = TABLES[t][0]
        with self.lock:
            self.mem[t].pop(key, None)
            self.db.execute(f'DELETE FROM "{t}" WHERE "{pk}"=?', (key,))

    # kv
    def kv_get(self, k, default=None):
        r = self.get("kv", k)
        return json.loads(r["v"]) if r else default

    def kv_set(self, k, v):
        self.put("kv", {"k": k, "v": json.dumps(v)})

    def next_counter(self, name: str) -> int:
        with self.lock:
            n = int(self.kv_get(name, 0)) + 1
            self.kv_set(name, n)
            return n

    # cases
    def new_case(self, case_id: str, channel: str, node: str | None, now: float | None = None) -> dict:
        now = int(now or time.time())
        c = {"case_id": case_id, "channel": channel, "node": node, "priority": 3, "reason": None, "needs_human": False,
             "autopilot": True, "owner": None, "state": "open", "facts": {}, "watch": None, "beacon": None,
             "open_question": None, "questions_10min": 0, "last_checkin_ts": None, "next_checkin_ts": None,
             "missed_checkins": 0, "quiet_until_ts": 0, "created_ts": now, "updated_ts": now,
             # extras (kept in `extra`)
             "history": [], "answers": {}, "q_times": [], "unanswered_q": 0, "q_since_checkin": False,
             "sos_since_ts": None, "last_answer_ts": None, "last_seen_ts": now, "last_phrase_ts": 0, "lost": False,
             "clips": [], "last_event": None, "replan": False, "gemini_flag": None}
        return self.put("cases", c)

    def case(self, cid) -> dict | None:
        return self.get("cases", cid)

    def save_case(self, c: dict):
        c["updated_ts"] = int(time.time())
        self.put("cases", c)

    def cases(self, include_closed=False) -> list[dict]:
        return [c for c in self.all("cases") if include_closed or c.get("state") != "closed"]


class EventLog:
    """chDB event log: one writer thread owns the single Session; reads go through the same thread."""

    DDL = ("CREATE TABLE IF NOT EXISTS events (event_id String, ts DateTime64(3), node String, case_id String, kind String, "
           "payload String, source String, model_version String, version UInt64) ENGINE = ReplacingMergeTree(version) ORDER BY (event_id)")
    KINDS = {"beacon", "snapshot", "watch_event", "facts", "report", "decision", "approval", "task", "update", "sync"}

    def __init__(self, path: Path | str, store: Store, enabled: bool = True):
        self.path, self.store, self.enabled = str(path), store, enabled
        self.q: "queue.Queue" = queue.Queue()
        self.ok = False
        self.error = None
        self.count = 0
        if enabled:
            self.thread = threading.Thread(target=self._run, daemon=True, name="chdb-writer")
            self.thread.start()

    def log(self, kind: str, payload, node: str = "", case_id: str = "", source: str = "", model_version: str = "", event_id: str | None = None, ts: float | None = None):
        if not self.enabled:
            return
        row = {"event_id": event_id or new_id(), "ts": round(ts or time.time(), 3), "node": node or "", "case_id": case_id or "",
               "kind": kind, "payload": payload if isinstance(payload, str) else json.dumps(payload, default=str),
               "source": source or "", "model_version": model_version or "", "version": self.store.next_counter("chdb_version")}
        self.q.put(("w", row, None))

    def query(self, sql: str, timeout: float = 10) -> list[dict]:
        """Run a SELECT on the writer thread; returns JSONEachRow rows."""
        if not self.enabled:
            return []
        f: Future = Future()
        self.q.put(("r", sql, f))
        return f.result(timeout=timeout)

    def flush(self, timeout=10):
        if self.enabled:
            self.query("SELECT 1", timeout)

    def _run(self):
        try:
            from chdb import session as chs
            Path(self.path).parent.mkdir(parents=True, exist_ok=True)
            sess = chs.Session(self.path)
            sess.query(self.DDL)
            self.ok = True
        except Exception as e:  # pragma: no cover
            self.error = repr(e)
            return
        while True:
            item = self.q.get()
            batch = [item]
            while item[0] == "w" and not self.q.empty() and len(batch) < 500:
                nxt = self.q.get()
                batch.append(nxt)
                if nxt[0] != "w":
                    break
            writes = [b[1] for b in batch if b[0] == "w"]
            if writes:
                try:
                    data = "\n".join(json.dumps(w) for w in writes)
                    sess.query("INSERT INTO events FORMAT JSONEachRow " + data)
                    self.count += len(writes)
                except Exception as e:
                    self.error = repr(e)
            for b in batch:
                if b[0] == "r":
                    try:
                        res = sess.query(b[1], "JSONEachRow")
                        txt = res.bytes().decode() if hasattr(res, "bytes") else str(res)
                        b[2].set_result([json.loads(l) for l in txt.splitlines() if l.strip()])
                    except Exception as e:
                        b[2].set_exception(e)
