"""HQ relay loop (COMMAND §14.7, user-approved 2026-11-28).

Down: poll HQ GET /api/hq_outbox?post=<SITE> every HQ_POLL_S while the uplink is on; each new item becomes a "From HQ"
card in Decide now. HQ never commands: the section leader approves (picks a team) or declines (with a reason).
Up: /api/hq_feed carries hq_requests [{hq_id, status, reason, team, case_id, ts}] so HQ sees the outcome.
"""
from __future__ import annotations

import asyncio
import time

import httpx

from . import config, executor
from .store import new_id

DECLINE_REASONS = ("need it here", "team offline", "not possible")


def card_text(item: dict, hub) -> str:
    t, a = item.get("type"), item.get("args") or {}
    free = sum(1 for x in hub.store.all("team") if x.get("status") == "free")
    p1 = sum(1 for c in hub.store.cases() if c.get("priority") == 1 and c.get("state") == "open" and not c.get("has_task"))
    why = (a.get("reason") or item.get("rationale") or "").strip()
    if t == "preposition":
        n = a.get("count") or 1
        res = str(a.get("resource") or "team").replace("_", " ")
        dest = a.get("to_post_name") or config.POST_NAMES.get(a.get("to_post"), a.get("to_post") or "?")
        return f"HQ request: send {n} {res} to {dest}. Why: {why} You'd keep {max(0, free - 1)} free teams for {p1} life-threatening (P1)."
    if t == "reprioritise":
        ids = ", ".join(a.get("case_ids") or [])
        lvl = "Life-threatening (P1)" if a.get("to_priority") == 1 else "Urgent (P2)"
        return f"HQ request: raise {ids} to {lvl}. Why: {why}"
    if t == "risk_zone":
        return f"HQ warning: {a.get('hazard', 'hazard')} risk {a.get('level', '')}, outlook {a.get('outlook', '')}. {why}"
    return f"HQ note ({t}): {why}"


def kind(item: dict) -> str:
    """'team' needs a team pick, 'priority' an update_case, 'info' just an acknowledge."""
    t, a = item.get("type"), item.get("args") or {}
    if t == "preposition" and a.get("from_post") == config.SITE:
        return "team"
    if t == "reprioritise" and a.get("post") == config.SITE:
        return "priority"
    return "info"


class HQLink:
    def __init__(self, hub, url: str | None = None):
        self.hub = hub
        self.url = (url or config.HQ_URL).rstrip("/")
        self.client = httpx.AsyncClient(timeout=5)
        self.last_poll_ts = None
        self.last_error = None

    # ---- state ------------------------------------------------------------------------------------------------------
    def requests(self) -> list[dict]:
        return sorted(self.hub.store.kv_get("hq_requests", []) or [], key=lambda r: r["received_ts"])

    def _save(self, reqs: list[dict]):
        self.hub.store.kv_set("hq_requests", reqs)
        self.hub.dash_dirty()

    def get(self, hq_id: str) -> dict | None:
        return next((r for r in self.requests() if r["hq_id"] == hq_id), None)

    def _update(self, hq_id: str, **kw) -> dict | None:
        reqs = self.requests()
        for r in reqs:
            if r["hq_id"] == hq_id:
                r.update(kw)
                self._save(reqs)
                return r
        return None

    def status(self) -> dict:
        return {"url": self.url, "last_poll_ts": self.last_poll_ts, "error": self.last_error,
                "pending": sum(1 for r in self.requests() if r["status"] == "pending")}

    # ---- down: poll -------------------------------------------------------------------------------------------------
    @staticmethod
    def normalise(it: dict) -> dict:
        """HQ outbox v2 ({request_id, kind, title, detail, case_ids, resource, to_post}) → {id, type, args, rationale}."""
        if "request_id" not in it:
            return it
        a = {"case_ids": it.get("case_ids") or [], "to_post": it.get("to_post"), "resource": it.get("resource"),
             "reason": it.get("detail"), "title": it.get("title")}
        if it.get("kind") == "preposition":
            a["from_post"] = config.SITE
        if it.get("kind") == "reprioritise":
            a.update(post=config.SITE, to_priority=it.get("to_priority", 1))
        return {"id": it["request_id"], "type": it.get("kind"), "args": a, "rationale": it.get("detail"),
                "approved_ts": it.get("approved_ts"), "approved_by": it.get("approved_by")}

    def ingest(self, items: list[dict]) -> int:
        items = [self.normalise(i) for i in items]
        reqs = self.requests()
        seen = {r["hq_id"] for r in reqs}
        new = 0
        for it in items:
            if not it.get("id") or it["id"] in seen:
                continue
            r = {"hq_id": it["id"], "type": it.get("type"), "args": it.get("args") or {}, "rationale": it.get("rationale"),
                 "approved_ts": it.get("approved_ts"), "received_ts": int(time.time()), "kind": kind(it),
                 "text": card_text(it, self.hub), "status": "pending", "reason": None, "team": None, "case_id": None, "ts": None}
            reqs.append(r)
            seen.add(r["hq_id"])
            new += 1
            self.hub.log.log("hq_request", r)
            for cid in r["args"].get("case_ids") or []:
                c = self.hub.store.case(cid)
                if c:
                    executor.journey(c, "hq_request", "HQ", r["text"][:120], hq_id=r["hq_id"])
                    self.hub.store.save_case(c)
        if new:
            self._save(reqs)
            self.hub.note(f"{new} new request(s) from HQ")
        return new

    async def poll_once(self) -> int:
        r = await self.client.get(f"{self.url}/api/hq_outbox", params={"post": config.SITE})
        r.raise_for_status()
        self.last_poll_ts, self.last_error = int(time.time()), None
        return self.ingest(r.json().get("items") or [])

    async def run(self):
        while True:
            g = self.hub.globalsvc
            if g and g.uplink:
                try:
                    await self.poll_once()
                except Exception as e:
                    self.last_error = type(e).__name__
            await asyncio.sleep(config.HQ_POLL_S)

    # ---- operator decisions ------------------------------------------------------------------------------------------
    def approve(self, hq_id: str, team_id: str | None = None, by: str = "operator") -> dict | None:
        r = self.get(hq_id)
        if not r or r["status"] != "pending":
            return None
        hub, now = self.hub, int(time.time())
        if r["kind"] == "team":
            team = hub.store.get("team", str(team_id)) if team_id else None
            if not team or team.get("status") != "free":
                return None  # the dashboard only offers free teams; stale click
            dest = r["args"].get("to_post_name") or config.POST_NAMES.get(r["args"].get("to_post"), r["args"].get("to_post"))
            task = {"task_id": new_id("t-"), "team_id": str(team_id), "case_id": "", "hq_id": hq_id,
                    "brief": f"HQ request: go to {dest}. {r['args'].get('reason') or ''}"[:200], "priority": 2, "status": "sent", "ts": now}
            hub.store.put("task", task)
            team.update(status="busy", task_id=task["task_id"])
            hub.store.put("team", team)
            payload = {"task_id": task["task_id"], "team": str(team_id), "watch": "", "brief": task["brief"], "priority": 2, "origin": "hq", "simulated": False}
            if team.get("simulated"):
                hub.sim_task(payload)
            elif team.get("node"):
                hub.send_down(team["node"], "task", payload)
            hub.log.log("task", task, node=team.get("node") or "")
            r = self._update(hq_id, status="accepted", team=str(team_id), ts=now, by=by)
            hub.note(f"HQ request → Team {team_id} briefed (approved by {by})")
        elif r["kind"] == "priority":
            for cid in r["args"].get("case_ids") or []:
                c = hub.store.case(cid)
                if c:
                    call = {"name": "update_case", "arguments": {"id": cid, "priority": r["args"].get("to_priority", 1),
                                                                   "reason": ("HQ: " + (r["args"].get("reason") or ""))[:80]}}
                    executor.apply_call(hub, c, call, "A2", time.time())
                    executor.journey(c, "decision", by, "Approved HQ priority raise", hq_id=hq_id)
                    hub.store.save_case(c)
            r = self._update(hq_id, status="done", case_id=",".join(r["args"].get("case_ids") or []), ts=now, by=by)
            hub.note(f"HQ request → priority raised (approved by {by})")
        else:
            r = self._update(hq_id, status="accepted", ts=now, by=by, reason="acknowledged")
            hub.note("HQ note acknowledged")
        hub.log.log("hq_request", r)
        return r

    def decline(self, hq_id: str, reason: str, by: str = "operator") -> dict | None:
        r = self.get(hq_id)
        if not r or r["status"] != "pending":
            return None
        reason = reason if reason in DECLINE_REASONS else (reason or "not possible")[:60]
        r = self._update(hq_id, status="declined", reason=reason, ts=int(time.time()), by=by)
        for cid in r["args"].get("case_ids") or []:
            c = self.hub.store.case(cid)
            if c:
                executor.journey(c, "decision", by, f"Declined HQ request: {reason}", hq_id=hq_id)
                self.hub.store.save_case(c)
        self.hub.note(f"HQ request declined: {reason}")
        self.hub.log.log("hq_request", r)
        return r

    def on_task_ack(self, task: dict, status: str):
        if status == "done":
            self._update(task["hq_id"], status="done", ts=int(time.time()))
        elif status == "declined":
            self._update(task["hq_id"], status="declined", reason="team declined", ts=int(time.time()))

    def feed(self) -> list[dict]:
        return [{"hq_id": r["hq_id"], "request_id": r["hq_id"], "status": "received" if r["status"] == "pending" else r["status"],
                 "reason": r.get("reason"), "note": r.get("reason"), "by": r.get("by"), "team": r.get("team"),
                 "case_id": r.get("case_id"), "ts": r.get("ts") or r["received_ts"]} for r in self.requests()]
