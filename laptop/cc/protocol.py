"""cairn.street.v1 (PHONE.md §5): envelope, seq ordering, de-dup, outbox. Shared by app.py and mock_street.py."""
from __future__ import annotations

import time
import uuid
from collections import OrderedDict
from typing import Any, Optional

from pydantic import BaseModel, ConfigDict

SCHEMA = "cairn.street.v1"
UP_TYPES = {"hello", "beacon", "snapshot", "watch_event", "facts", "report", "clip", "local_decision", "tool_result", "task_ack"}
DOWN_TYPES = {"hello_ack", "case_view", "tool_calls", "task", "update"}
LATEST_ONLY = {"beacon", "snapshot", "case_view"}


class Envelope(BaseModel):
    model_config = ConfigDict(extra="allow")
    schema_: str = SCHEMA
    type: str
    id: str
    ts: int
    node: str
    seq: Optional[int] = None
    payload: dict = {}

    @classmethod
    def parse(cls, d: dict) -> "Envelope":
        d = dict(d)
        d["schema_"] = d.pop("schema", SCHEMA)
        return cls.model_validate(d)


class CaseViewItem(BaseModel):
    model_config = ConfigDict(extra="allow")
    watch: str
    priority: int
    reason: Optional[str] = None
    needs_human: bool = False
    autopilot: bool = True
    facts: dict = {}


class CaseView(BaseModel):
    cases: list[CaseViewItem]


def now_ms() -> int:
    return int(time.time() * 1000)


def envelope(type_: str, node: str, payload: dict, id_: str | None = None, seq: int | None = None) -> dict:
    e = {"schema": SCHEMA, "type": type_, "id": id_ or str(uuid.uuid4()), "ts": now_ms(), "node": node, "payload": payload}
    if seq is not None:
        e["seq"] = seq
    return e


def ack(node: str, acked_id: str, seq: int | None = None) -> dict:
    return envelope("ack", node, {"id": acked_id}, seq=seq)


class Dedup:
    """Remembers seen message ids (LRU)."""

    def __init__(self, cap: int = 20000):
        self.cap, self.seen = cap, OrderedDict()

    def check_and_add(self, mid: str) -> bool:
        """True if new."""
        if mid in self.seen:
            self.seen.move_to_end(mid)
            return False
        self.seen[mid] = True
        if len(self.seen) > self.cap:
            self.seen.popitem(last=False)
        return True


class Orderer:
    """Releases messages in per-connection seq order; buffers gaps up to `gap_s`, then skips (logs seq_gap)."""

    def __init__(self, gap_s: float = 5.0):
        self.gap_s = gap_s
        self.reset()

    def reset(self, expected: int = 1):
        self.expected, self.buf, self.gap_since = expected, {}, None
        self.gaps: list[tuple[int, int]] = []

    def push(self, msg: dict, now: float | None = None) -> list[dict]:
        now = time.time() if now is None else now
        seq = msg.get("seq")
        if msg.get("type") == "hello":
            self.reset(1)
        if not isinstance(seq, int):
            return [msg]
        if seq < self.expected:
            return [msg]  # late duplicate / resend; de-dup decides
        self.buf[seq] = msg
        return self._drain(now)

    def _drain(self, now: float) -> list[dict]:
        out = []
        while self.expected in self.buf:
            out.append(self.buf.pop(self.expected))
            self.expected += 1
        self.gap_since = (self.gap_since or now) if self.buf else None
        return out

    def flush_expired(self, now: float | None = None) -> list[dict]:
        now = time.time() if now is None else now
        if not self.buf or self.gap_since is None or now - self.gap_since < self.gap_s:
            return []
        nxt = min(self.buf)
        self.gaps.append((self.expected, nxt - 1))
        self.expected = nxt
        self.gap_since = None
        return self._drain(now)


class Outbox:
    """Unacked down messages for one node (survives reconnects). case_view is latest-only."""

    def __init__(self, cap: int = 1000):
        self.cap = cap
        self.items: "OrderedDict[str, dict]" = OrderedDict()  # id -> {"env","created","last_sent","tries"}

    def add(self, env: dict) -> None:
        if env["type"] in LATEST_ONLY:
            for k in [k for k, v in self.items.items() if v["env"]["type"] == env["type"]]:
                del self.items[k]
        self.items[env["id"]] = {"env": env, "created": time.time(), "last_sent": 0.0, "tries": 0}
        while len(self.items) > self.cap:
            victim = next((k for k, v in self.items.items() if v["env"]["type"] in ("case_view", "tool_calls")), None)
            if victim is None:
                break  # never drop task/update
            del self.items[victim]

    def ack(self, mid: str) -> bool:
        return self.items.pop(mid, None) is not None

    def due(self, now: float | None = None, max_backoff: float = 30) -> list[dict]:
        now = time.time() if now is None else now
        out = []
        for it in self.items.values():
            backoff = 0 if it["tries"] == 0 else min(max_backoff, 2 ** (it["tries"] - 1))
            if now - it["last_sent"] >= backoff:
                out.append(it)
        return out

    def mark_sent(self, it: dict, now: float | None = None):
        it["last_sent"] = time.time() if now is None else now
        it["tries"] += 1

    def reset_tries(self):
        for it in self.items.values():
            it["tries"], it["last_sent"] = 0, 0.0

    def drop_stale_tool_calls(self, max_age: float, now: float | None = None) -> list[dict]:
        now = time.time() if now is None else now
        stale = [k for k, v in self.items.items() if v["env"]["type"] == "tool_calls" and now - v["created"] > max_age]
        return [self.items.pop(k)["env"] for k in stale]


def parse_evt(line: str) -> dict[str, Any]:
    """'EVT,answer,ARE_YOU_TRAPPED,yes,wrist' -> {'name':'answer','args':[...]}"""
    parts = (line or "").strip().split(",")
    if parts and parts[0] == "EVT":
        parts = parts[1:]
    return {"name": parts[0] if parts else "", "args": parts[1:]}
