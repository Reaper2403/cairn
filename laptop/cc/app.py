"""CAIRN command centre server (COMMAND.md). Run: laptop/.venv/bin/uvicorn cc.app:app --app-dir laptop --host 0.0.0.0 --port 8001"""
from __future__ import annotations

import asyncio
import json
import os
import time
from contextlib import asynccontextmanager
from pathlib import Path

import httpx
from fastapi import FastAPI, HTTPException, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, Response

from . import config, executor, scheduler
from .coordinator import Coordinator, model_display
from .protocol import Dedup, Orderer, Outbox, ack, envelope, parse_evt
from .rules import watch_state
from .store import TABLES, EventLog, Store, new_id

TABLES_PK = {k: v[0] for k, v in TABLES.items()}
from .validator import normalize_call

PRIORITY_WORDS = {1: "Life-threatening (P1)", 2: "Urgent (P2)", 3: "Stable (P3)"}

CC = config.CC_DIR
QUESTIONS = {"ARE_YOU_OK", "ARE_YOU_TRAPPED", "ARE_YOU_HURT", "CAN_YOU_MOVE", "ANYONE_WITH_YOU", "BREATHING_OK", "MOVE_IF_HEAR"}
EVENT_NAMES = {"answer", "check", "sos", "sos_cancel", "fall", "impact", "still_long"}
WATCHED = ("body_state", "sos_active", "needs_attention", "proximity")


class StreetLink:
    def __init__(self, node: str, ws: WebSocket, ip: str | None):
        self.node, self.ws, self.ip = node, ws, ip
        self.seq_out = 0
        self.orderer = Orderer(config.SEQ_GAP_BUFFER_S)
        self.lock = asyncio.Lock()

    async def send(self, env: dict):
        async with self.lock:
            self.seq_out += 1
            env = {**env, "seq": self.seq_out}
            await self.ws.send_text(json.dumps(env))


class Hub:
    def __init__(self, data_dir: Path | None = None, enable_chdb: bool = True, use_model: bool = True):
        data_dir = Path(data_dir or config.DATA_DIR)
        self.store = Store(data_dir / "cc.sqlite")
        self.log = EventLog(data_dir / "events.chdb", self.store, enabled=enable_chdb)
        self.data_dir = data_dir
        self.links: dict[str, StreetLink] = {}
        self.outboxes: dict[str, Outbox] = {}
        self.dedup = Dedup()
        self.virtual: dict[str, WebSocket] = {}
        self.virtual_locks: dict[str, asyncio.Lock] = {}
        self.dash: set[WebSocket] = set()
        self.dash_lock = asyncio.Lock()
        self.dash_is_dirty = True
        self.buddy: list[dict] = []
        self.notes: list[str] = []
        self.coordinator = Coordinator(self)
        self.coordinator.use_model = use_model
        kv = self.store.kv_get("auto_dispatch", None)  # Setup toggle (persisted) wins over the env default
        self.auto_dispatch = bool(kv) if kv is not None else config.AUTO_DISPATCH
        self.caseview_state: dict[str, dict] = {}
        self.sim = None
        self.globalsvc = None
        from .hqlink import HQLink
        self.hqlink = HQLink(self)
        self.bg: list[asyncio.Task] = []
        self.started = time.time()
        from collections import deque
        self.event_times: deque = deque(maxlen=20000)
        self._seed_teams()

    def _seed_teams(self):
        if not self.store.get("team", "2"):
            self.store.put("team", {"team_id": "2", "node": "P1", "status": "offline", "task_id": None, "simulated": False})
        if not self.store.get("team", "1"):
            self.store.put("team", {"team_id": "1", "node": "SIM", "status": "free", "task_id": None, "simulated": True})

    # ---- lifecycle ------------------------------------------------------------------------------------------------
    async def start(self):
        from .globalsvc import GlobalSvc
        from .sim import Sim
        self.sim = Sim(self)
        self.globalsvc = GlobalSvc(self)
        await self.coordinator.refresh_model_version()
        for c in self.store.cases(include_closed=True):  # teams held by cases closed before this fix
            if c.get("state") == "closed" and c.get("has_task"):
                self._release_team(c, "case closed")
                self.store.save_case(c)
        for c in self.store.cases():  # a real rescuer must never hold a task for a simulated victim
            t = self.store.get("task", c.get("has_task")) if c.get("has_task") else None
            tm = self.store.get("team", t["team_id"]) if t else None
            if c.get("channel") == "sim" and tm and not tm.get("simulated"):
                self._release_team(c, "real team never serves a simulated victim")
                self.store.save_case(c)
        for team in self.store.all("team"):  # orphaned: the team's task is no longer the case's live task
            t = self.store.get("task", team.get("task_id")) if team.get("task_id") else None
            c = self.store.case(t["case_id"]) if t else None
            if t and (not c or c.get("has_task") != t["task_id"]):
                self._release_team({"case_id": t["case_id"], "has_task": t["task_id"], "journey": (c or {}).get("journey", [])}, "case closed or reopened")
        self.bg.append(asyncio.create_task(scheduler.run(self)))
        self.bg.append(asyncio.create_task(self.coordinator.model_loop()))
        self.bg.append(asyncio.create_task(self._dash_loop()))
        self.bg.append(asyncio.create_task(self.globalsvc.run()))
        self.bg.append(asyncio.create_task(self.hqlink.run()))

    async def stop(self):
        if self.sim:
            self.sim.stop()
        for t in self.bg:
            t.cancel()

    def note(self, text: str):
        self.notes.append(f"{executor.hhmm()} {text}")
        del self.notes[:-50]
        self.dash_dirty()

    # ---- down path ------------------------------------------------------------------------------------------------
    def send_down(self, node: str, type_: str, payload: dict) -> str:
        env = envelope(type_, "CC", payload)
        ob = self.outboxes.setdefault(node, Outbox(config.OUTBOX_CAP))
        ob.add(env)
        self.kick(node)
        return env["id"]

    def kick(self, node: str):
        link = self.links.get(node)
        if link:
            asyncio.get_event_loop().create_task(self.flush_outbox(node))

    async def flush_outbox(self, node: str):
        link, ob = self.links.get(node), self.outboxes.get(node)
        if not link or not ob:
            return
        for it in ob.due(max_backoff=config.RETRY_MAX_S):
            ob.mark_sent(it)
            try:
                await link.send(it["env"])
            except Exception as e:
                self.note(f"send {it['env']['type']} to {node} failed: {e!r}")
                return
            if it["env"]["type"] in ("task", "update"):  # trace the core hop
                self.log.log("down", {"type": it["env"]["type"], "id": it["env"]["id"], "seq": link.seq_out, "tries": it["tries"],
                                      "task_id": it["env"]["payload"].get("task_id")}, node=node, case_id=it["env"]["payload"].get("watch") or "")

    def send_virtual(self, id4: str, cmd: str):
        ws = self.virtual.get(id4)
        self.log.log("watch_event", {"down": cmd}, case_id=id4, node="virtual")
        if ws:
            asyncio.get_event_loop().create_task(self._vsend(id4, ws, {"t": "cmd", "data": cmd}))

    async def _vsend(self, id4, ws, frame):
        async with self.virtual_locks.setdefault(id4, asyncio.Lock()):
            try:
                await ws.send_text(json.dumps(frame))
            except Exception:
                pass

    def sim_command(self, case_id: str, cmd: str):
        if self.sim:
            self.sim.command(case_id, cmd)

    def sim_task(self, payload: dict):
        if self.sim:
            self.sim.task(payload)

    # ---- up path: street ------------------------------------------------------------------------------------------
    async def on_street_message(self, link: StreetLink, msg: dict):
        mtype, mid = msg.get("type"), msg.get("id")
        if mtype == "ack":
            ob = self.outboxes.get(link.node)
            if ob:
                aid = (msg.get("payload") or {}).get("id")
                it = ob.items.get(aid)
                if it and it["env"]["type"] == "task":  # the phone has it: never send this task again (no duplicate cards)
                    t = self.store.get("task", it["env"]["payload"].get("task_id"))
                    if t:
                        t["delivered"] = True
                        self.store.put("task", t)
                ob.ack(aid)
        elif mid:
            await link.send(ack("CC", mid))
        # acks are processed at once but still occupy their seq slot
        for m in link.orderer.push(msg):
            if m.get("type") != "ack":
                await self.process(link, m)

    async def process(self, link: StreetLink, m: dict):
        if not m.get("id") or not self.dedup.check_and_add(m["id"]):
            return
        node, t, p = link.node, m.get("type"), m.get("payload") or {}
        self.event_times.append(time.time())
        if t == "hello":
            await self.on_hello(link, p)
            return
        if t in ("beacon", "snapshot", "watch_event", "facts", "report"):
            cid = p.get("watch") or p.get("id4") or ""
            self.log.log(t, p, node=node, case_id=cid if isinstance(cid, str) else "", event_id=m["id"], ts=(m.get("ts") or 0) / 1000 or None)
        handler = getattr(self, f"up_{t}", None)
        if handler:
            handler(node, p)
        else:
            self.note(f"unknown up type {t} from {node}")
        self.dash_dirty()

    async def on_hello(self, link: StreetLink, p: dict):
        await link.send(envelope("hello_ack", "CC", {"time": int(time.time())}))
        for team in self.store.all("team"):
            if team.get("node") == link.node and team["status"] == "offline":
                team["status"] = "busy" if team.get("task_id") else "free"
                self.store.put("team", team)
        ob = self.outboxes.setdefault(link.node, Outbox(config.OUTBOX_CAP))
        ob.reset_tries()
        # a task the phone never acked (outbox lost on a CC restart, or a dropped socket) is sent again
        queued = {it["env"]["payload"].get("task_id") for it in ob.items.values() if it["env"]["type"] == "task"}
        for team in self.store.all("team"):
            t = self.store.get("task", team.get("task_id")) if team.get("node") == link.node and team.get("task_id") else None
            if t and t.get("status") == "sent" and not t.get("delivered") and t["task_id"] not in queued:
                tc = self.store.case(t.get("case_id") or "") or {}
                self.send_down(link.node, "task", {"task_id": t["task_id"], "team": t["team_id"], "watch": t.get("case_id") or "",
                                                   "simulated": tc.get("channel") == "sim",
                                                   "brief": t["brief"], "priority": t.get("priority") or 2})
                self.note(f"task {t['task_id']} re-sent to {link.node}")
        self.push_case_view(link.node, force=True)
        await self.flush_outbox(link.node)
        for c in self.store.cases():
            if c.get("node") == link.node and c.get("replan"):
                c["replan"] = False
                self.store.save_case(c)
                if c.get("last_event"):
                    self.coordinator.enqueue(c["case_id"], c["last_event"])
        self.note(f"phone {link.node} connected ({p.get('app')} {p.get('version')}, outbox {p.get('outbox')})")

    def on_disconnect(self, node: str):
        self.links.pop(node, None)
        for team in self.store.all("team"):
            if team.get("node") == node and not team.get("simulated"):
                team["status"] = "offline"
                self.store.put("team", team)
        self.note(f"phone {node} disconnected")

    def _case_for_watch(self, cid: str, channel: str, node: str | None) -> dict:
        c = self.store.case(cid)
        if not c:
            c = self.store.new_case(cid, channel, node)
            by = {"watch": f"rescuer phone {node}", "virtual": "judge's virtual watch", "sim": "simulated watch"}.get(channel, f"report via {node}")
            executor.journey(c, "found", by, "watch heard" if channel != "report" else "report received")
            self.store.save_case(c)
            self.note(f"new case {cid} ({channel})")
        return c

    def reopen(self, c: dict, why: str, force: bool = False):
        """Fresh incident on the same case id: closed case + new SOS/fall, or ANY case when the watch rebooted (force)."""
        if c.get("state") != "closed" and not force:
            return
        c["state"], c["closed_by"], c["autopilot"], c["owner"], c["taken_ts"] = "open", None, True, None, None
        c["close_mark"] = None
        c["facts"], c["answers"], c["reason"], c["priority"] = {}, {}, None, 3  # a new emergency: nothing from before is assumed
        self._release_team(c, "case reopened")  # old task belonged to the previous emergency
        c["has_task"], c["needs_human"] = None, False
        c["missed_checkins"], c["unanswered_q"], c["open_question"] = 0, 0, None
        for k in ("last_answer_ts", "first_contact_ts", "sos_since_ts", "next_checkin_ts", "last_checkin_ts", "last_phrase_ts", "last_transcript"):
            c[k] = None
        c["q_times"], c["questions_10min"], c["q_since_checkin"], c["history"] = [], 0, False, []  # model input starts clean
        executor.add_history(c, f"reopened: {why}")
        if c.get("journey"):  # earlier incident: kept, but HQ and the case file show only the current one
            c.setdefault("previous_journeys", []).append({"closed_ts": c.get("closed_ts"), "journey": c["journey"]})
            del c["previous_journeys"][:-5]
        c["journey"] = []
        c["created_ts"] = int(time.time())  # contact times count from this incident
        executor.journey(c, "found", "watch", f"reopened: {why}")
        self.note(f"{c['case_id']} reopened: {why}")
        self.dash_dirty()

    @staticmethod
    def _incident_change(c: dict, prev: dict, new: dict, cnt_new, cnt_prev, before: dict) -> str | None:
        """User rule: every watch boot is a new incident; a closed case + SOS off→on or a new SOS press is a new incident.
        Compared within one source (beacon vs previous beacon, snapshot vs previous snapshot)."""
        isnum = lambda x: isinstance(x, (int, float))
        if prev:
            if isnum(new.get("uptime_s")) and isnum(prev.get("uptime_s")) and new["uptime_s"] + 5 < prev["uptime_s"]:
                return "watch restarted (new incident)"
            if isnum(new.get("seq")) and isnum(prev.get("seq")) and new["seq"] < prev["seq"] and new["seq"] < 30:
                return "watch restarted (new incident)"
        if c.get("state") == "closed":
            sos_new = bool(new.get("sos_active") if "sos_active" in new else (new.get("interaction") or {}).get("sos_active"))
            if sos_new and not before.get("sos_active"):
                return "new SOS from the watch"
            if sos_new and isnum(cnt_new) and isnum(cnt_prev) and cnt_new > cnt_prev:
                return "new SOS press on the watch"
        return None

    @staticmethod
    def _wmark(c: dict) -> dict:
        """Watch counters that tell a new SOS from a latched one: uptime/seq (reboot) and sos_count (new press)."""
        w, b = c.get("watch") or {}, c.get("beacon") or {}
        it = w.get("interaction") or {}
        num = lambda *v: next((x for x in v if isinstance(x, (int, float))), None)
        return {"uptime": num(w.get("uptime_s"), b.get("uptime_s")), "seq": num(w.get("seq"), b.get("seq")),
                "sos_count": num(it.get("sos_count"), b.get("sos_count"))}

    def _new_sos_since_close(self, c: dict, before: dict) -> bool:
        m, now = c.get("close_mark") or {}, self._wmark(c)
        if not before.get("sos_active") or not m.get("sos"):
            return True  # (a) SOS went off→on, or the watch was not in SOS when the case was closed
        lower = lambda k: now.get(k) is not None and m.get(k) is not None and now[k] < m[k]
        if lower("uptime") or lower("seq"):
            return True  # (b) the watch rebooted since the close
        if now.get("sos_count") is not None and m.get("sos_count") is not None and now["sos_count"] > m["sos_count"]:
            return True  # (c) a new SOS press since the close
        return False

    def _observe(self, c: dict, before: dict):
        """Common bookkeeping after a beacon/snapshot: last seen, sos_since, snapshot_change event."""
        now = time.time()
        c["last_seen_ts"], c["lost"] = int(now), False
        after = watch_state(c)
        if c.get("state") == "closed" and after.get("fall_recent") and not before.get("fall_recent"):  # a new fall
            self.reopen(c, "new fall from the watch")
            before = {}  # triage from scratch
        if after["sos_active"] and not before.get("sos_active"):
            c["sos_since_ts"] = now
            executor.add_history(c, "sos")
        changed = [k for k in WATCHED if after.get(k) != before.get(k)]
        if changed:
            c["state_change_ts"] = now  # re-opens the 3-questions-per-5-min budget
        self.store.save_case(c)
        if changed and c.get("state") != "closed":
            self.coordinator.enqueue(c["case_id"], {"type": "snapshot_change", "detail": {
                "changed": changed, "from": {k: before.get(k) for k in changed}, "to": {k: after.get(k) for k in changed}}})

    def up_beacon(self, node, p):
        cid = p.get("id4") or (f"{int(p['device_id']) & 0xFFFF:04X}" if isinstance(p.get("device_id"), int) else str(p.get("device_id") or ""))
        if not cid:
            return
        c = self._case_for_watch(cid, "watch", node)
        before = watch_state(c) if (c.get("watch") or c.get("beacon")) else {}
        why = self._incident_change(c, c.get("beacon") or {}, p, p.get("sos_count"), (c.get("beacon") or {}).get("sos_count"), before)
        c["node"], c["beacon"] = node, p
        if why:
            self.reopen(c, why, force=True)
            before = {}
        self._observe(c, before)

    def up_snapshot(self, node, p, channel: str = "watch"):
        snap = p.get("snapshot") or {}
        cid = p.get("watch") or snap.get("device_id")
        if not cid:
            return
        c = self._case_for_watch(cid, channel, node)
        before = watch_state(c) if (c.get("watch") or c.get("beacon")) else {}
        if node:
            c["node"] = node
        prev = c.get("watch") or {}
        why = self._incident_change(c, prev, snap, (snap.get("interaction") or {}).get("sos_count"),
                                    (prev.get("interaction") or {}).get("sos_count"), before)
        c["watch"] = snap
        if why:
            self.reopen(c, why, force=True)
            before = {}
        self._observe(c, before)

    def up_watch_event(self, node, p, channel: str = "watch"):
        cid = p.get("watch")
        ev = p if p.get("name") else {**p, **parse_evt(p.get("line", ""))}
        if not cid:
            return
        c = self._case_for_watch(cid, channel, node)
        if node:
            c["node"] = node
        name, args = ev.get("name"), ev.get("args") or []
        now = time.time()
        event = None
        if name == "answer" and len(args) >= 2:
            qid, ans, mode = args[0], args[1], (args[2] if len(args) > 2 else "none")
            event = {"type": "answer", "detail": {"question_id": qid, "answer": ans, "mode": mode}}
            if c.get("open_question") and c["open_question"].get("qid") == qid:
                c["open_question"] = None
            c.setdefault("answers", {})[qid] = ans
            if ans in ("yes", "no"):
                c["last_answer_ts"] = now
                if (c.get("reason") or "").startswith("SOS, not yet contacted"):
                    c["reason"] = "SOS, answering"
                if not c.get("first_contact_ts"):
                    c["first_contact_ts"] = now
                c["unanswered_q"], c["missed_checkins"], c["q_since_checkin"] = 0, 0, False
            if qid == "ARE_YOU_TRAPPED" and ans in ("yes", "no"):
                c.setdefault("facts", {})["trapped"] = ans
            h = c.setdefault("history", [])
            for i in range(len(h) - 1, -1, -1):
                if h[i].endswith(f" {qid}") and "ask" in h[i]:
                    h[i] = f"{h[i]} -> {ans} ({mode})"[:80]
                    break
            else:
                executor.add_history(c, f"answer {qid} -> {ans} ({mode})")
        elif name == "check":
            res = "ok" if (args[:1] or ["ok"])[0] == "ok" else "no_response"
            event = {"type": "check", "detail": {"result": res}}
            if res == "ok":
                c["last_answer_ts"], c["missed_checkins"], c["unanswered_q"] = now, 0, 0
                if not c.get("first_contact_ts"):
                    c["first_contact_ts"] = now
            executor.add_history(c, f"check {res}")
        elif name == "sos" and args[:1] == ["no_response"]:
            event = {"type": "check", "detail": {"result": "no_response"}}
            executor.add_history(c, "check no_response")
        elif name in ("sos", "sos_cancel", "fall", "impact", "still_long"):
            event = {"type": name, "detail": {}}
            if name in ("sos", "fall", "impact"):
                self.reopen(c, f"new {name.upper() if name == 'sos' else name} from the watch")
            if name == "sos" and not c.get("sos_since_ts"):
                c["sos_since_ts"] = now
            if name in ("sos", "fall"):
                executor.add_history(c, name)
        elif name == "reopen_request":  # rescuer pressed "Reopen?" on the phone
            if c.get("state") == "closed":
                self.reopen(c, f"rescuer {node or ''} asked to reopen".replace("  ", " "))
                event = {"type": "sos", "detail": {"reopened_by": "rescuer"}}
        elif name == "screen" and args[:1] == ["TALK"]:
            self._rescuer_take_over(c, node)
        elif name == "give_back" or (name == "screen" and args[:1] == ["AUTO"]):
            if not c.get("autopilot", True):
                executor.journey(c, "decision", f"rescuer {node}", "given back to AI")
                self.store.save_case(c)
                self.release(c["case_id"])
                c = self.store.case(cid)
        self.store.save_case(c)
        if event:
            self.coordinator.enqueue(cid, event)

    def up_facts(self, node, p):
        cid = p.get("watch")
        if not cid:
            self.note("facts without watch ignored")
            return
        c = self._case_for_watch(cid, "watch", node)
        detail = {k: v for k, v in p.items() if k not in ("source", "model_version", "watch", "speaker", "transcript")}
        executor.merge_facts(c, detail)
        if p.get("transcript"):
            c["last_transcript"] = p["transcript"][:200]
            self._transcript(c, node, p.get("speaker"), p["transcript"])
        self.store.save_case(c)
        self.coordinator.enqueue(cid, {"type": "facts", "detail": detail})

    def up_report(self, node, p):
        detail = {k: v for k, v in p.items() if k not in ("source", "model_version", "transcript", "speaker")}
        cid = p.get("mentions_watch")
        if cid and self.store.case(cid):
            c = self.store.case(cid)
        else:
            cid = f"R-{self.store.next_counter('report_n')}"
            c = self.store.new_case(cid, "report", node)
            self.note(f"new report case {cid}")
        f = c.setdefault("facts", {})
        for k in ("people", "location_text", "hazards", "needs", "urgency", "near_watches"):
            if p.get(k) is not None:
                f[k] = p[k]
        if p.get("transcript"):
            c["last_transcript"] = p["transcript"][:200]
            self._transcript(c, node, p.get("speaker"), p["transcript"])
        executor.add_history(c, f"report: {(p.get('location_text') or '')[:50]}")
        self.store.save_case(c)
        self.coordinator.enqueue(cid, {"type": "report", "detail": detail})

    def _transcript(self, c: dict, node, speaker, text: str):
        """Case file: every transcript the phone sends (not just the newest), capped at 100."""
        t = c.setdefault("transcripts", [])
        if t and t[-1]["text"] == text[:1000]:
            return
        t.append({"ts": int(time.time()), "node": node, "speaker": speaker, "text": text[:1000]})
        del t[:-100]

    def _rescuer_take_over(self, c: dict, node):
        if c.get("owner") == (node or "rescuer") and not c.get("autopilot", True):
            return
        c["owner"], c["autopilot"], c["quiet_until_ts"], c["taken_ts"] = node or "rescuer", False, int(time.time() + 60), int(time.time())
        c["open_question"], c["next_checkin_ts"] = None, None
        for n, ob in self.outboxes.items():  # AI calls queued before the take-over must not reach the victim late
            for k in [k for k, it in ob.items.items() if it["env"]["type"] == "tool_calls" and it["env"]["payload"].get("watch") == c["case_id"]]:
                del ob.items[k]
        executor.add_history(c, f"rescuer {node} talking")
        executor.journey(c, "decision", f"rescuer {node}", f"rescuer {node} took over")
        self.note(f"{c['case_id']}: rescuer {node} took over (AI paused)")
        self.dash_dirty()

    def up_take_over(self, node, p):
        c = self.store.case(p.get("watch") or p.get("case_id") or "")
        if c:
            self._rescuer_take_over(c, node)
            self.store.save_case(c)

    def up_release(self, node, p):
        c = self.store.case(p.get("watch") or p.get("case_id") or "")
        if c and not c.get("autopilot", True):
            executor.journey(c, "decision", f"rescuer {node}", "given back to AI")
            self.release(c["case_id"])

    def up_op(self, node, p):  # phone sends {"op": "take_over"|"release", "watch": ...}
        if p.get("op") == "take_over":
            self.up_take_over(node, p)
        elif p.get("op") == "release":
            self.up_release(node, p)

    def up_clip(self, node, p):
        c = self.store.case(p.get("watch") or "")
        if c:
            c.setdefault("clips", []).append({**p, "node": node, "ts": int(time.time())})
            if p.get("transcript"):
                self._transcript(c, node, p.get("speaker") or p.get("dir"), p["transcript"])
            self.store.save_case(c)

    def up_local_decision(self, node, p):
        c = self.store.case(p.get("watch") or "")
        self.log.log("decision", p, node=node, case_id=p.get("watch") or "", source=f"phone-{p.get('source')}")
        if not c:
            return
        now = time.time()
        for call in p.get("calls") or []:
            try:
                executor.apply_call(self, c, normalize_call(call), "A0", now)
            except Exception:
                pass
        c["replan"] = True
        self.store.save_case(c)
        self.buddy_add({"ts": int(now), "case": c["case_id"], "event": "local_decision", "source": f"phone {p.get('source')}",
                        "calls": [{"name": x.get("name"), "verdict": "executed on phone"} for x in p.get("calls") or []]})
        if node in self.links and c.get("last_event"):
            c["replan"] = False
            self.coordinator.enqueue(c["case_id"], c["last_event"])

    def up_tool_result(self, node, p):
        d = next((d for d in self.store.all("decision") if d.get("out_msg_id") == p.get("in_reply_to")), None)
        if not d:
            return
        idx = p.get("call_index", 0)
        calls = d.get("out_calls") or []
        res = d.setdefault("results", {})
        res[str(idx)] = {"status": p.get("status"), "detail": p.get("detail")}
        replanned = d.setdefault("replanned", [])
        self.store.put("decision", d)
        if p.get("status") == "failed" and idx not in replanned and idx < len(calls):
            replanned.append(idx)
            self.store.put("decision", d)
            self.coordinator.enqueue(d["case_id"], {"type": "tool_failed", "detail": {"tool": calls[idx]["name"], "detail": p.get("detail") or "failed"}})

    def up_task_ack(self, node, p):
        executor.task_ack(self, p.get("task_id"), p.get("status"), p.get("note") or "")

    # ---- virtual watches ------------------------------------------------------------------------------------------
    def virtual_frame(self, id4: str, frame: dict):
        self.event_times.append(time.time())
        if frame.get("t") == "snap":
            snap = dict(frame.get("data") or {})
            snap["device_id"] = id4
            if not isinstance(snap.get("proximity"), dict):
                snap["proximity"] = {}
            snap["proximity"]["band"] = "unknown"
            self.log.log("snapshot", snap, node="virtual", case_id=id4)
            self.up_snapshot(None, {"watch": id4, "snapshot": snap}, channel="virtual")
        elif frame.get("t") == "evt":
            line = frame.get("data") or ""
            self.log.log("watch_event", {"line": line}, node="virtual", case_id=id4)
            self.up_watch_event(None, {"watch": id4, "line": line, **parse_evt(line)}, channel="virtual")
        self.dash_dirty()

    # ---- teams ----------------------------------------------------------------------------------------------------
    def team_free(self, team_id: str):
        cands = [c for c in self.store.cases() if c.get("priority") == 1 and not c.get("has_task") and c.get("state") == "open"]
        if cands:
            cands.sort(key=lambda c: c.get("created_ts") or 0)
            self.coordinator.enqueue(cands[0]["case_id"], {"type": "team_free", "detail": {"team": str(team_id)}})

    # ---- operator actions -----------------------------------------------------------------------------------------
    def take_over(self, cid: str, by: str = "operator"):
        c = self.store.case(cid)
        if c:
            c["owner"], c["autopilot"], c["taken_ts"] = by, False, int(time.time())
            executor.add_history(c, f"taken over by {by}")
            self.store.save_case(c)

    def release(self, cid: str):
        c = self.store.case(cid)
        if c:
            c["owner"], c["quiet_until_ts"] = None, 0  # the take-over quiet window must not block the AI resuming
            executor.add_history(c, "released")
            self.store.save_case(c)
            self.coordinator.enqueue(cid, {"type": "released", "detail": {}})

    def _release_team(self, c: dict, why: str):
        """Closing a case frees its team: task cancelled, team free, phone told to drop the card (task_cancel)."""
        t = self.store.get("task", c.get("has_task")) if c.get("has_task") else None
        if not t or t.get("status") in ("done", "declined", "cancelled"):
            return
        t["status"], t["note"] = "cancelled", why
        self.store.put("task", t)
        self.log.log("task", t, case_id=c["case_id"])
        team = self.store.get("team", t["team_id"])
        if team and team.get("task_id") == t["task_id"]:
            team.update(status="free" if team.get("status") != "offline" else "offline", task_id=None)
            self.store.put("team", team)
            if team.get("node") and not team.get("simulated"):
                self.send_down(team["node"], "task_cancel", {"task_id": t["task_id"], "team": t["team_id"], "watch": c["case_id"], "reason": why,
                                                              "simulated": c.get("channel") == "sim"})
        c["has_task"] = None
        executor.journey(c, "done", "you (operator)" if "operator" in why or "closed" in why else "command centre", f"Team {t['team_id']} released: {why}")
        self.dash_dirty()

    def demo_reset(self):
        """One-click demo reset: forget every case (archived in kv), cancel tasks, free teams, clear approvals/alerts/HQ
        requests/outboxes, restart the sim from t=0, keep HQ link + auto-dispatch + model, tell every phone (demo_reset)."""
        now = int(time.time())
        if self.sim:
            self.sim.stop()
        n_cases = len(self.store.cases(include_closed=True))
        # wipe the whole case history (the chDB event log keeps everything for audit / HQ sync)
        for tbl in ("cases", "decision", "task", "approval", "alert"):
            for row in list(self.store.all(tbl)):
                self.store.delete(tbl, row[TABLES_PK[tbl]])
        self.store.kv_set("case_archive", [])
        for t in self.store.all("team"):
            t.update(status="free" if (t.get("simulated") or t.get("node") in self.links) else "offline", task_id=None)
            self.store.put("team", t)
        self.store.kv_set("hq_requests", [])
        self.notes.clear()
        self.outboxes.clear()
        self.coordinator.pending.clear()
        self.coordinator.thinking.clear()
        self.buddy.clear()
        self.caseview_state.clear()
        self.store.kv_set("auto_dispatch", True)
        self.auto_dispatch = True
        self.log.log("demo_reset", {"ts": now, "cases_wiped": n_cases}, source="cc")
        for node in list(self.links):
            self.send_down(node, "demo_reset", {"ts": now})
            self.push_case_view(node, force=True)
        if self.sim:
            self.sim.start("ahr_street")
        self.note("DEMO RESET: all cases forgotten (archived), teams free, sim restarted")
        self.dash_dirty()
        try:  # tell Global HQ too (best effort, after our own reset so its next feed read is clean)
            asyncio.get_event_loop().create_task(self._hq_reset())
        except RuntimeError:
            pass

    async def _hq_reset(self):
        try:
            await self.hqlink.client.post(f"{self.hqlink.url}/api/demo_reset", timeout=2)
        except Exception as e:
            self.note(f"HQ reset not reached: {type(e).__name__}")

    def close_case(self, cid: str, by: str = "operator"):
        c = self.store.case(cid)
        if c:
            c["state"], c["closed_by"], c["closed_ts"] = "closed", by, int(time.time())
            c["close_mark"] = {**self._wmark(c), "sos": watch_state(c)["sos_active"]} if (c.get("watch") or c.get("beacon")) else {"sos": False}
            self._release_team(c, "case closed")
            self.store.save_case(c)
            for a in self.store.all("alert"):
                if a["case_id"] == cid:
                    a["acked"] = True
                    self.store.put("alert", a)

    def ack_alert(self, alert_id: str):
        a = self.store.get("alert", alert_id)
        if a:
            a["acked"] = True
            self.store.put("alert", a)

    def new_judge(self) -> dict:
        js = self.store.all("judge")
        if len(js) >= config.JUDGE_MAX:
            raise ValueError("judge cap reached")
        n = len(js) + 1
        code = f"J{n}{os.urandom(1).hex().upper()}"
        id4 = f"V{n:03X}"
        j = {"code": code, "id4": id4, "ts": int(time.time())}
        self.store.put("judge", j)
        return j

    # ---- case_view ------------------------------------------------------------------------------------------------
    def case_view_for(self, node: str) -> dict:
        items = []
        for c in sorted(self.store.cases(), key=lambda c: (c.get("priority") or 3, c.get("created_ts") or 0)):
            if c.get("node") == node or (not c.get("node") and c.get("channel") in ("report", "sim")):
                items.append({"watch": c["case_id"], "priority": c.get("priority") or 3, "reason": c.get("reason"),
                              "needs_human": needs_you(c), "autopilot": bool(c.get("autopilot", True)),
                              "facts": c.get("facts") or {}})
        for c in self.store.cases(include_closed=True):  # closed cases stay visible as closed (phone restart can tell them apart)
            if c.get("state") == "closed" and c.get("node") == node:
                items.append({"watch": c["case_id"], "status": "closed"})
        return {"cases": items}

    def push_case_view(self, node: str, force: bool = False):
        now = time.time()
        st = self.caseview_state.setdefault(node, {"last": 0, "hash": None})
        cv = self.case_view_for(node)
        h = json.dumps(cv, sort_keys=True)
        due_full = now - st["last"] >= config.CASEVIEW_FULL_S
        if force or (h != st["hash"] and now - st["last"] >= config.CASEVIEW_MIN_GAP_S) or due_full:
            st["last"], st["hash"] = now, h
            self.send_down(node, "case_view", cv)

    # ---- dashboard ------------------------------------------------------------------------------------------------
    def dash_dirty(self):
        self.dash_is_dirty = True

    def dash_event(self, ev: dict):
        self.dash_dirty()
        self.pending_dash_events = getattr(self, "pending_dash_events", []) + [ev]

    def buddy_add(self, entry: dict):
        self.buddy.append(entry)
        del self.buddy[:-80]
        self.dash_dirty()

    def on_decision(self, d: dict, case: dict):
        ev = d["event"]
        if not any(e["step"] == "triaged" for e in case.get("journey") or []):
            c = self.store.case(case["case_id"]) or case
            pr = c.get("priority") or 3
            executor.journey(c, "triaged", "local AI (model)" if d["source"] == "model" else "safety rule",
                             f"{PRIORITY_WORDS.get(pr, 'P' + str(pr))}" + (f": {c.get('reason')}" if c.get("reason") else ""))
            j = c["journey"]
            esc_i = next((i for i, e in enumerate(j) if e["step"] == "escalated"), None)
            if esc_i is not None:  # the alert was raised inside this same decision: triage comes first
                j.insert(esc_i, j.pop())
            self.store.save_case(c)
        calls = []
        for v, e in zip(d["validator"], d["executed"]):
            call = next((c for c in d["calls"] if c["name"] == v["name"]), {})
            calls.append({"name": v["name"], "args": call.get("arguments"), "verdict": v["verdict"], "autonomy": v["autonomy"], "status": e.get("status")})
        victim = [c for c in calls if c["name"] in ("play_phrase", "ask_victim") and c["verdict"] == "ok"]
        rescuer = [c for c in calls if c["name"] in ("brief_team", "request_human") and c["verdict"] == "ok"]
        self.buddy_add({"saw": saw(d), "checks": checks(d), "model_version": d.get("model_version"), "ts": d["ts"], "case": case["case_id"], "channel": case.get("channel"), "event": ev.get("type"),
                        "detail": ev.get("detail"), "source": d["source"], "fallback_reason": d.get("fallback_reason"), "model_rejected": d.get("model_rejected") or [],
                        "latency_ms": d["latency_ms"], "calls": calls, "victim": victim, "rescuer": rescuer,
                        "reason": case.get("reason")})
        if self.globalsvc:
            self.globalsvc.maybe_second_opinion(d, case)

    def hq_feed(self, now: float | None = None) -> dict:
        """COMMAND §14.6 cairn.hq.v1: aggregates + case summaries only (no transcripts, facts text or voice)."""
        now = time.time() if now is None else now
        cases = self.store.cases()
        contacted = [c for c in cases if c.get("first_contact_ts")]
        fast = [c for c in contacted if c["first_contact_ts"] - (c.get("created_ts") or 0) <= 300]
        dec = {"A0": 0, "A1": 0, "A2": 0}
        for d in self.store.all("decision"):
            for v in d.get("validator") or []:
                if v.get("verdict") == "ok" and v.get("autonomy") in dec:
                    dec[v["autonomy"]] += 1
        g = self.globalsvc
        return {"schema": "cairn.hq.v1", "site": config.SITE, "ts": int(now), "uplink": bool(g and g.uplink),
                "kpis": {"located": len(cases), "p1_open": sum(1 for c in cases if c.get("priority") == 1 and c.get("state") not in ("reached", "closed")),
                         "reached_5min_pct": round(100 * len(fast) / len(contacted)) if contacted else 0,
                         "events_total": int(self.store.kv_get("chdb_version", 0)),
                         "teams_free": sum(1 for t in self.store.all("team") if t.get("status") == "free"),
                         "needs_human": sum(1 for c in cases if c.get("needs_human") and c.get("state") != "closed"),
                         "p1_waiting_no_team": sum(1 for c in cases if c.get("priority") == 1 and c.get("state") == "open" and not c.get("has_task"))},
                "post": {"site": config.SITE, "name": config.POST_NAME},
                "hq_requests": self.hqlink.feed(),
                "cases": [{"id": c["case_id"], "label": self.label(c), "simulated": c.get("channel") == "sim",
                           "journey": c.get("journey") or [], "channel": c.get("channel"), "priority": c.get("priority"), "state": c.get("state"),
                           "needs_human": needs_you(c), "autopilot": bool(c.get("autopilot", True)),
                           "previous_journeys": [{"closed_ts": p.get("closed_ts"), "journey": p.get("journey") or []} for p in c.get("previous_journeys") or []],
                           "last_answer_s": int(now - c["last_answer_ts"]) if c.get("last_answer_ts") else None,
                           "band": watch_state(c)["proximity"], "last_seen_s": int(now - (c.get("last_seen_ts") or c.get("created_ts") or now)),
                           "first_contact_s": int(c["first_contact_ts"] - (c.get("created_ts") or 0)) if c.get("first_contact_ts") else None}
                          for c in sorted(cases, key=lambda c: (c.get("priority") or 3, c.get("created_ts") or 0))],
                "teams": [{"id": str(t["team_id"]), "status": t.get("status"), "simulated": bool(t.get("simulated"))} for t in self.store.all("team")],
                "decisions": dec,
                "events_per_min": sum(1 for t in self.event_times if now - t <= 60)}

    def dash_state(self) -> dict:
        cases = sorted(self.store.cases(), key=lambda c: (c.get("priority") or 3, -(1 if c.get("needs_human") else 0), c.get("created_ts") or 0))
        out_cases = []
        for c in cases:
            w = watch_state(c)
            out_cases.append({"id": c["case_id"], "channel": c.get("channel"), "node": c.get("node"), "priority": c.get("priority"),
                              "reason": c.get("reason"), "needs_human": needs_you(c), "autopilot": c.get("autopilot"),
                              "owner": c.get("owner"), "state": c.get("state"), "band": w["proximity"], "lost": c.get("lost"),
                              "watch": w, "facts": c.get("facts"), "history": c.get("history", [])[-60:], "transcripts": c.get("transcripts", [])[-30:],
                              "open_question": c.get("open_question"), "missed_checkins": c.get("missed_checkins"),
                              "clips": c.get("clips", [])[-20:], "gemini": c.get("gemini_flag"),
                              "judge": c.get("channel") == "virtual", "transcript": c.get("last_transcript"),
                              "answers": c.get("answers") or {}, "place": self._place(c),
                              "label": self.label(c), "taken_s": int(time.time() - c["taken_ts"]) if c.get("taken_ts") and not c.get("autopilot", True) else None, "journey": c.get("journey") or [],
                              "previous_journeys": [{"closed_ts": p.get("closed_ts"), "hops": len(p.get("journey") or [])} for p in c.get("previous_journeys") or []],
                              "last_contact_s": int(time.time() - c["last_answer_ts"]) if c.get("last_answer_ts") else None,
                              "age_s": int(time.time() - (c.get("created_ts") or time.time())),
                              "team": (self.store.get("task", c["has_task"]) or {}).get("team_id") if c.get("has_task") else None})
        g = self.globalsvc
        now = time.time()
        recent = [x for x in self.store.all("decision") if now - (x.get("ts") or 0) <= 600]
        lat = [x["latency_ms"] for x in recent if x.get("source") == "model" and x.get("latency_ms") is not None]
        alld = self.store.all("decision")
        coord = {"decisions_10min": len(recent), "model_10min": sum(1 for x in recent if x.get("source") == "model"),
                 "latency_ms": int(sorted(lat)[len(lat) // 2]) if lat else None,
                 "decisions": len(alld), "rejections": sum(1 for x in alld for v in x.get("validator") or [] if str(v.get("verdict", "")).startswith("rejected")),
                 "human_approvals": sum(1 for a in self.store.all("approval") if a["status"] == "approved"),
                 "auto_dispatched": sum(1 for t in self.store.all("task") if t.get("auto"))}
        return {"t": "state", "now": int(time.time()), "cases": out_cases, "coord": coord,
                "approvals": [{**a, **self._why(a)} for a in self.store.all("approval") if a["status"] == "pending"],
                "alerts": [a for a in self.store.all("alert") if not a.get("acked")],
                "teams": [{**t, "task": self.store.get("task", t.get("task_id")) if t.get("task_id") else None} for t in self.store.all("team")],
                "buddy": self.buddy[-40:], "notes": self.notes[-10:],
                "links": list(self.links), "model": {"ok": self.coordinator.model_ok, "version": self.coordinator.model_version,
                                                     "enabled": self.coordinator.use_model, "thinking": {k: int(time.time() - v) for k, v in self.coordinator.thinking.items()},
                                                     "display": model_display(self.coordinator.model_version, self.coordinator.model_ok and self.coordinator.use_model), "prompt": self.coordinator.prompt_source},
                "global": g.status() if g else {}, "sim": {"running": bool(self.sim and self.sim.running), "scenario": self.sim.scenario_name if self.sim else None},
                "judges": self.store.all("judge"), "auto_dispatch": self.auto_dispatch,
                "updates": [u for u in self.store.all("official_update") if u["status"] == "pending"],
                "hq_queue": max(0, int(self.store.kv_get("chdb_version", 0)) - int(self.store.kv_get("last_synced_version", 0))),
                "post": {"site": config.SITE, "name": config.POST_NAME},
                "hq": {**self.hqlink.status(), "requests": self.hqlink.requests()[-20:]},
                "recent_approvals": sorted([a for a in self.store.all("approval") if a["status"] != "pending"], key=lambda a: a.get("decided_ts") or 0)[-10:]}

    def _why(self, a: dict) -> dict:
        d = self.store.get("decision", a.get("decision_id")) if a.get("decision_id") else None
        return {"saw": saw(d), "source": d.get("source")} if d else {}

    def label(self, c: dict) -> str:
        """One visible identity on every screen (phone, post, HQ): 'Case S01 · Sinzig'."""
        return f"Case {c['case_id']} · {config.POST_NAME}"

    def _place(self, c: dict) -> str | None:
        f = c.get("facts") or {}
        label = (c.get("watch") or {}).get("sim_label") if isinstance(c.get("watch"), dict) else None
        if f.get("location_text"):
            return str(f["location_text"])
        if label:
            return str(label).replace("SIM: ", "").split(",")[0]
        team = next((t for t in self.store.all("team") if c.get("node") and t.get("node") == c.get("node")), None)
        return f"near Team {team['team_id']}" if team else None

    async def _dash_loop(self):
        while True:
            await asyncio.sleep(0.5)
            evs = getattr(self, "pending_dash_events", [])
            self.pending_dash_events = []
            if not self.dash_is_dirty and not evs:
                continue
            self.dash_is_dirty = False
            msg = json.dumps({**self.dash_state(), "events": evs}, default=str)
            for ws in list(self.dash):
                try:
                    async with self.dash_lock:
                        await ws.send_text(msg)
                except Exception:
                    self.dash.discard(ws)

    def dash_op(self, op: dict):
        o = op.get("op")
        if o == "approve":
            executor.decide_approval(self, op["approval_id"], True)
        elif o == "decline":
            executor.decide_approval(self, op["approval_id"], False)
        elif o == "auto_dispatch":
            self.auto_dispatch = bool(op.get("on"))
            self.store.kv_set("auto_dispatch", self.auto_dispatch)
            self.note(f"auto-dispatch (A1) {'on' if self.auto_dispatch else 'off'}")
        elif o == "cancel_task":  # operator recalls an auto-dispatched team; no auto-dispatch for this case for 10 min
            c = self.store.case(op["case_id"])
            if c and c.get("has_task"):
                self._release_team(c, "cancelled by operator")
                c["no_auto_until"] = int(time.time()) + 600
                executor.add_history(c, "you cancelled the AI's dispatch")
                self.store.save_case(c)
                self.coordinator.enqueue(c["case_id"], {"type": "approval", "detail": {"tool": "brief_team", "status": "declined"}})
        elif o == "reopen":  # operator reopens a closed case as a fresh incident
            c = self.store.case(op["case_id"])
            if c and c.get("state") == "closed":
                self.reopen(c, "reopened by operator")
                self.store.save_case(c)
                self.coordinator.enqueue(c["case_id"], {"type": "sos", "detail": {"reopened_by": "operator"}})
        elif o == "send_team":  # manual dispatch by the operator (a human decided: no approval card)
            c, t = self.store.case(op["case_id"]), self.store.get("team", str(op.get("team")))
            if c and t and t.get("status") == "free" and not c.get("has_task"):
                executor.journey(c, "decision", "you (operator)", f"Sent Team {t['team_id']} manually")
                executor.create_task(self, c, str(t["team_id"]), f"{c['case_id']}: {c.get('reason') or 'check victim'}"[:200], c.get("priority") or 2)
                self.store.save_case(c)
        elif o == "touch":  # operator still talking: reset the take-over nudge
            c = self.store.case(op["case_id"])
            if c:
                c["taken_ts"] = int(time.time())
                self.store.save_case(c)
        elif o == "hq_approve":
            self.hqlink.approve(op["hq_id"], op.get("team"))
        elif o == "hq_decline":
            self.hqlink.decline(op["hq_id"], op.get("reason") or "not possible")
        elif o == "ack_alert":
            self.ack_alert(op["alert_id"])
        elif o == "take_over":
            self.take_over(op["case_id"])
        elif o == "release":
            self.release(op["case_id"])
        elif o == "close":
            self.close_case(op["case_id"])
        elif o == "uplink":
            self.globalsvc.set_uplink(bool(op.get("on")))
        elif o == "demo_reset":
            self.demo_reset()
        elif o == "sim_start":
            self.sim.start(op.get("scenario") or "ahr_street")
        elif o == "sim_stop":
            self.sim.stop()
        elif o == "new_judge":
            self.new_judge()
        elif o == "update_approve":
            self.globalsvc.approve_update(op["update_id"], True)
        elif o == "update_reject":
            self.globalsvc.approve_update(op["update_id"], False)
        elif o == "model":
            self.coordinator.use_model = bool(op.get("on"))
        elif o == "ask":  # human-issued question (operator owns the case); no validator: a human decided
            c = self.store.case(op["case_id"])
            if c and op.get("question_id") in QUESTIONS:
                self.operator_ask(c, op["question_id"])
        elif o == "show_team":  # free text to a victim: typed by a human only (A2 by construction)
            c = self.store.case(op["case_id"])
            text = (op.get("text") or "")[:120]
            if c and text:
                self._show_team(c, text)
        self.dash_dirty()

    def operator_ask(self, c: dict, qid: str):
        call = {"name": "ask_victim", "arguments": {"id": c["case_id"], "question_id": qid}}
        executor.apply_call(self, c, call, "A0", time.time())
        c["history"][-1] = c["history"][-1].replace("ask ", "you asked ")
        self.store.save_case(c)
        executor.route(self, {"decision_id": "operator"}, c, [call], [])

    def _show_team(self, c: dict, text: str):
        cmd = f"SHOW,TEAM,{text}"
        executor.add_history(c, f"operator message: {text[:40]}")
        self.store.save_case(c)
        if c["channel"] == "virtual":
            self.send_virtual(c["case_id"], cmd)
        elif c["channel"] == "sim":
            self.sim_command(c["case_id"], cmd)
        # watch: no free-text tool exists in cairn.street.v1 (PHONE §5); shown on the phone via case history only


EVENT_WORDS = {"snapshot_change": "watch update", "answer": "answer", "sos": "SOS", "check": "check-in", "checkin_due": "check-in due",
               "team_free": "a team is free", "approval": "your decision", "tool_failed": "message to watch failed", "report": "rescuer report",
               "facts": "rescuer voice note", "released": "given back to AI", "fall": "fall", "impact": "impact"}


def needs_you(c: dict) -> bool:
    """One rule for 'needs you' (dashboard, phone case_view, HQ feed): flagged, no team on it, not reached/closed."""
    return bool(c.get("needs_human")) and not c.get("has_task") and c.get("state") not in ("reached", "closed")


def saw(d: dict) -> str:
    """'What it saw': only fields from the decision's own model input (no invented reasoning)."""
    inp, ev = d.get("input") or {}, d.get("event") or {}
    c = inp.get("case") or {}
    w = c.get("watch") or {}
    det = ev.get("detail") or {}
    bits = [EVENT_WORDS.get(ev.get("type"), ev.get("type") or "event")]
    if ev.get("type") == "answer" and det.get("question_id"):
        bits[0] = f"answer {det['question_id']} = {det.get('answer')}"
    if ev.get("type") == "snapshot_change" and det.get("changed"):
        bits[0] = "changed: " + ", ".join(det["changed"][:3])
    if w.get("sos_active"):
        bits.append("SOS on")
    if w.get("hr_bpm"):
        bits.append(f"HR {w['hr_bpm']}" + {1: " ↑", -1: " ↓"}.get(w.get("hr_trend"), ""))
    if w.get("body_state") and w["body_state"] not in ("normal", "unknown"):
        bits.append(str(w["body_state"]).replace("_", " "))
    if c.get("missed_checkins"):
        bits.append(f"{c['missed_checkins']} missed check-ins")
    if c.get("minutes_since_contact"):
        bits.append(f"{c['minutes_since_contact']} min since contact")
    free = [t["id"] for t in inp.get("teams") or [] if t.get("status") == "free"]
    bits.append(f"free teams: {', '.join(free) or 'none'}")
    return " · ".join(bits)


CHECKS = {"brief_team": ["team exists and is free", "no ETA promise"], "play_phrase": ["language matches", "phrase rate ok", "no help promised before a team"],
          "ask_victim": ["one question open at a time", "≤6 questions / 10 min"], "update_case": ["right case id", "lowering priority needs you"],
          "request_human": ["right case id"], "set_checkin": ["right case id"], "resume_autopilot": ["nobody owns the case", "no ETA promise"],
          "merge_reports": ["both cases exist"]}


def checks(d: dict) -> list[str]:
    """'What the validator checked': the rules that ran for each called tool (COMMAND §9), schema always."""
    out = ["schema"]
    for v in d.get("validator") or []:
        for c in CHECKS.get(v.get("name"), []):
            if c not in out:
                out.append(c)
    return out


def qr_svg(data: str) -> str:
    import qrcode
    import qrcode.image.svg
    img = qrcode.make(data, image_factory=qrcode.image.svg.SvgPathImage, box_size=8)
    return img.to_string().decode()


def lan_ip() -> str:
    import socket
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("10.255.255.255", 1))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except Exception:
        return "127.0.0.1"


def create_app(data_dir=None, enable_chdb=True, use_model=True, start_bg=True) -> FastAPI:
    config.load_env()
    hub = Hub(data_dir, enable_chdb, use_model)

    @asynccontextmanager
    async def lifespan(app):
        hub.loop = asyncio.get_running_loop()
        if start_bg:
            await hub.start()
        else:
            from .globalsvc import GlobalSvc
            from .sim import Sim
            hub.sim, hub.globalsvc = Sim(hub), GlobalSvc(hub)
        yield
        await hub.stop()

    app = FastAPI(lifespan=lifespan)
    app.state.hub = hub

    @app.websocket("/ws/street/{node}")
    async def ws_street(ws: WebSocket, node: str):
        await ws.accept()
        link = StreetLink(node, ws, ws.client.host if ws.client else None)
        old = hub.links.get(node)
        hub.links[node] = link
        try:
            while True:
                txt = await ws.receive_text()
                try:
                    msg = json.loads(txt)
                except json.JSONDecodeError:
                    continue
                await hub.on_street_message(link, msg)
        except WebSocketDisconnect:
            pass
        finally:
            if hub.links.get(node) is link:
                hub.on_disconnect(node)

    @app.websocket("/ws/virtual/{id4}")
    async def ws_virtual(ws: WebSocket, id4: str):
        await ws.accept()
        hub.virtual[id4] = ws
        try:
            while True:
                try:
                    hub.virtual_frame(id4, json.loads(await ws.receive_text()))
                except json.JSONDecodeError:
                    continue
        except WebSocketDisconnect:
            pass
        finally:
            if hub.virtual.get(id4) is ws:
                hub.virtual.pop(id4, None)

    @app.websocket("/ws/dash")
    async def ws_dash(ws: WebSocket):
        await ws.accept()
        hub.dash.add(ws)
        await ws.send_text(json.dumps(hub.dash_state(), default=str))
        try:
            while True:
                try:
                    hub.dash_op(json.loads(await ws.receive_text()))
                except (json.JSONDecodeError, KeyError) as e:
                    hub.note(f"bad dashboard op: {e!r}")
                except ValueError as e:
                    hub.note(str(e))
        except WebSocketDisconnect:
            pass
        finally:
            hub.dash.discard(ws)

    @app.get("/", response_class=HTMLResponse)
    async def dashboard():
        return (CC / "templates" / "dashboard.html").read_text()

    @app.get("/v/{code}", response_class=HTMLResponse)
    async def virtual_page(code: str):
        j = hub.store.get("judge", code.upper())
        if not j:
            raise HTTPException(404, "unknown judge code")
        return (CC / "templates" / "virtual.html").read_text().replace("{{ID4}}", j["id4"]).replace("{{CODE}}", j["code"])

    @app.get("/static/{name}")
    async def static(name: str):
        p = (CC / "static" / name).resolve()
        if p.parent != (CC / "static").resolve() or not p.is_file():
            raise HTTPException(404)
        return FileResponse(p)

    @app.get("/qr.svg")
    async def qr(data: str):
        return Response(qr_svg(data), media_type="image/svg+xml")

    @app.get("/api/state")
    async def state():
        return JSONResponse(json.loads(json.dumps(hub.dash_state(), default=str)))

    @app.post("/api/op")
    async def op(req: Request):
        hub.dash_op(await req.json())
        return {"ok": True}

    @app.get("/api/lan")
    async def lan():
        return {"ip": lan_ip(), "port": config.PORT, "ssid": os.environ.get("CAIRN_FIELD_SSID"), "pass_set": bool(os.environ.get("CAIRN_FIELD_PASS"))}

    @app.get("/api/field_qr.svg")
    async def field_qr():
        ssid, pw = os.environ.get("CAIRN_FIELD_SSID"), os.environ.get("CAIRN_FIELD_PASS")
        if not ssid:
            raise HTTPException(404, "set CAIRN_FIELD_SSID / CAIRN_FIELD_PASS (from the phone START screen)")
        return Response(qr_svg(f"WIFI:T:WPA;S:{ssid};P:{pw or ''};;"), media_type="image/svg+xml")

    @app.get("/api/clip/{clip_id}.wav")
    async def clip(clip_id: str):
        cache = hub.data_dir / "clips" / f"{clip_id}.wav"
        if not cache.is_file():
            node = next((cl.get("node") for c in hub.store.cases() for cl in c.get("clips", []) if cl.get("clip_id") == clip_id), None)
            link = hub.links.get(node or "")
            if not link or not link.ip:
                raise HTTPException(404, "phone not connected")
            async with httpx.AsyncClient(timeout=5) as cl:
                r = await cl.get(f"http://{link.ip}:8000/api/clips/{clip_id}.wav")
            if r.status_code != 200:
                raise HTTPException(502, f"phone returned {r.status_code}")
            cache.parent.mkdir(parents=True, exist_ok=True)
            cache.write_bytes(r.content)
        return FileResponse(cache, media_type="audio/wav")

    @app.get("/api/outbox")
    async def outbox():
        """Debug: unacked down messages per node (type, id, tries, age)."""
        now = time.time()
        return {n: {"linked": n in hub.links, "items": [{"type": it["env"]["type"], "id": it["env"]["id"], "tries": it["tries"],
                                                          "age_s": int(now - it["created"]), "task_id": it["env"]["payload"].get("task_id")}
                                                         for it in ob.items.values() if it["env"]["type"] != "case_view"]}
                for n, ob in hub.outboxes.items()}

    @app.get("/api/events")
    async def events(kind: str | None = None, case_id: str | None = None, limit: int = 100):
        where = []
        if kind:
            where.append(f"kind = '{kind.replace(chr(39), '')}'")
        if case_id:
            where.append(f"case_id = '{case_id.replace(chr(39), '')}'")
        sql = "SELECT event_id, toString(ts) AS ts, node, case_id, kind, source, model_version, version, payload FROM events FINAL"
        if where:
            sql += " WHERE " + " AND ".join(where)
        sql += f" ORDER BY version DESC LIMIT {int(limit)}"
        return await asyncio.to_thread(hub.log.query, sql)

    @app.get("/api/hq_case/{cid}")
    async def hq_case(cid: str):
        """One case's hops for HQ (structured only, no transcripts or voice)."""
        c = hub.store.case(cid)
        if not c:
            raise HTTPException(404)
        hop = {"task": "team_assigned", "accepted": "en_route", "done": "reached"}
        return JSONResponse({"id": cid, "label": hub.label(c), "priority": c.get("priority"), "state": c.get("state"),
                             "hops": [{"t": j["ts"], "hop": hop.get(j["step"], j["step"]), "text": (j.get("text") or "")[:100], "by": j["by"]}
                                      for j in c.get("journey") or []]}, headers={"Access-Control-Allow-Origin": "*"})

    @app.get("/api/hq_feed")
    async def hq_feed():
        return JSONResponse(hub.hq_feed(), headers={"Access-Control-Allow-Origin": "*"})

    @app.get("/healthz")
    async def healthz():
        llama = await hub.coordinator.refresh_model_version()
        return {"ok": True, "llama_server": llama, "model_version": hub.coordinator.model_version,
                "chdb": {"ok": hub.log.ok, "rows_written": hub.log.count, "error": hub.log.error},
                "uplink": hub.globalsvc.uplink if hub.globalsvc else False, "links": list(hub.links)}

    return app


app = create_app() if os.environ.get("CAIRN_NO_APP") != "1" else None
