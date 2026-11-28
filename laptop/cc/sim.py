"""Simulated victims and simulated Team 1 (COMMAND §5.4). Everything here is SIMULATED and labelled so."""
from __future__ import annotations

import asyncio
import copy
import json
import time

from . import config

SCEN_DIR = config.CC_DIR / "scenarios"


class Sim:
    def __init__(self, hub, speed: float = 1.0):
        self.hub, self.speed = hub, speed
        self.running = False
        self.scenario_name = None
        self.policies: dict[str, dict] = {}
        self.last_snap: dict[str, dict] = {}
        self.tasks: set[asyncio.Task] = set()
        self.main: asyncio.Task | None = None

    def _spawn(self, coro):
        t = asyncio.get_event_loop().create_task(coro)
        self.tasks.add(t)
        t.add_done_callback(self.tasks.discard)
        return t

    def start(self, name: str = "ahr_street"):
        self.stop()
        timeline = json.loads((SCEN_DIR / f"{name}.json").read_text())
        self.running, self.scenario_name = True, name
        self.main = self._spawn(self._run(sorted(timeline, key=lambda e: e["t_s"])))
        self.hub.note(f"SIM scenario {name} started (simulated victims)")

    def stop(self):
        if self.running:
            self.hub.note("SIM stopped")
        self.running = False
        for t in list(self.tasks):
            t.cancel()

    async def _run(self, timeline):
        t0 = time.time()
        for e in timeline:
            delay = e["t_s"] / self.speed - (time.time() - t0)
            if delay > 0:
                await asyncio.sleep(delay)
            self.apply(e)
        # keep sending snapshots every 2 s so cases don't go lost
        while self.running:
            await asyncio.sleep(2 / self.speed)
            for sid, snap in self.last_snap.items():
                self._snap(sid, snap)

    def apply(self, e: dict):
        sid, kind, data = e["id"], e["kind"], e.get("data")
        if kind == "answer_policy":
            self.policies[sid] = data
        elif kind == "snapshot":
            snap = copy.deepcopy(data)
            snap["device_id"] = sid
            self.last_snap[sid] = snap
            self._snap(sid, snap)
        elif kind == "event":
            self._evt(sid, data)

    def _snap(self, sid, snap):
        self.hub.up_snapshot(None, {"watch": sid, "snapshot": snap}, channel="sim")
        self.hub.dash_dirty()

    def _evt(self, sid, line):
        from .protocol import parse_evt
        self.hub.log.log("watch_event", {"watch": sid, "line": line}, node="sim", case_id=sid, source="sim")
        self.hub.up_watch_event(None, {"watch": sid, "line": line, **parse_evt(line)}, channel="sim")
        self.hub.dash_dirty()

    # ---- commands to sim victims ---------------------------------------------------------------------------------
    def command(self, sid: str, cmd: str):
        self.hub.log.log("watch_event", {"down": cmd}, node="sim", case_id=sid, source="sim")
        parts = cmd.split(",")
        if parts[0] == "ASK" and len(parts) > 1:
            qid = parts[1]
            pol = self.policies.get(sid) or {"default": "yes", "delay_s": 4}
            ans = (pol.get("per_question") or {}).get(qid, pol.get("default", "yes"))
            if ans != "none":
                self._spawn(self._answer_later(sid, qid, ans, float(pol.get("delay_s", 4))))

    async def _answer_later(self, sid, qid, ans, delay):
        await asyncio.sleep(delay / self.speed)
        if self.running or sid in self.last_snap:
            self._evt(sid, f"EVT,answer,{qid},{ans},touch")

    # ---- simulated Team 1 ----------------------------------------------------------------------------------------
    def task(self, payload: dict):
        self._spawn(self._team(payload))

    async def _team(self, p):
        from . import executor
        await asyncio.sleep(config.SIM_TEAM_ACCEPT_S / self.speed)
        executor.task_ack(self.hub, p["task_id"], "accepted", "simulated team")
        await asyncio.sleep(config.SIM_TEAM_DONE_S / self.speed)
        executor.task_ack(self.hub, p["task_id"], "done", "simulated team")
