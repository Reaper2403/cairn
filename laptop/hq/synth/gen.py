"""Deterministic generator for SIMULATED command posts cc-1..cc-4 (GLOBAL.md; COMMAND §13 rows).

Produces exactly the rows a real command centre writes to its event log and syncs to ClickHouse Cloud (COMMAND §14.1):
kinds beacon, snapshot, watch_event, facts, report, decision, approval, task, update, sync, with payloads in the real
shapes (PHONE §5 up-message payloads, cairn.watch.v1 snapshots, decoded beacon v1, EVT lines, Interpreter facts/report,
decision rows with the §7.1 input + tools.json calls + validator verdicts + model_version).

Every row has `source = "sim"` (the real `source` of a decision stays inside its payload) and `site = cc-N`.
Timeline: scenario minute 0 = incident start (06:00 in the narrative); each row has `t` (minutes) and `synced_at`
(the minute its post's uplink window pushes it to the Cloud, or None if it never syncs). The replay maps minutes to wall time.
"""
from __future__ import annotations

import json
import random
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))  # laptop/ for cairn_beacon (frozen enums)
from cairn_beacon import FLAG_BITS  # noqa: E402

from .. import config  # noqa: E402
from . import policy  # noqa: E402

T_END = 360.0
# Uplink windows per post in scenario minutes (same schedule as the dashboard simulation, diagrams/global_view/sim.js)
UPLINK = {"cc-1": [(0, 22), (95, 140), (250, 360)], "cc-2": [(0, 60), (182, 360)],
          "cc-3": [(38, 120), (200, 240), (300, 360)], "cc-4": [(0, 150), (176, 360)]}
N_CASES = {"cc-1": 88, "cc-2": 64, "cc-3": 102, "cc-4": 118}
SEVERITY = {"cc-1": 0.62, "cc-2": 0.5, "cc-3": 0.58, "cc-4": 0.42}   # share of trapped victims (upstream hit harder)
SYNC_EVERY_MIN = 0.5
MODEL_V1 = "cairn-coordinator-4b-v1.Q4_K_M.gguf"
MODEL_V2 = "cairn-coordinator-4b-v2.Q4_K_M.gguf"
V2_AT = {"cc-4": 176.0}   # cc-4 picked up the retrained model at its 07:56 sync (story of the audit-and-teach loop)
ERR = {MODEL_V1: 0.09, MODEL_V2: 0.04}

STREETS = {"cc-1": ["Brückenstraße", "Tunnelstraße", "Roßberg", "Altenburger Straße", "Kirchweg"],
           "cc-2": ["Ahr-Rotweinstraße", "Laacher Hof", "Winzerstraße", "Im Mönchgarten"],
           "cc-3": ["Bachstraße", "Hauptstraße", "Ahrweg", "Teichstraße", "Römerstraße"],
           "cc-4": ["Telegrafenstraße", "Kreuzstraße", "Poststraße", "Landgrafenstraße", "Mittelstraße", "Kurgartenstraße"]}
VOICE = {"de": [("ich bin eingeklemmt, mein Bein", {"trapped": "yes", "injury": ["leg"], "distress": "high"}),
                ("ich kann mich kaum bewegen", {"distress": "med"}),
                ("Meine Frau ist auch hier, wir sind zu zweit", {"others_present": 1, "distress": "med"}),
                ("Ich blute am Arm", {"injury": ["arm", "bleeding"], "distress": "high"}),
                ("Das Wasser steigt, bitte schnell", {"distress": "high"}),
                ("Mein Kind ist bei mir, es weint", {"others_present": 1, "needs_human": True, "distress": "high"}),
                ("ich bin oben im ersten Stock", {"trapped": "no", "distress": "low"})],
         "en": [("my leg is caught", {"trapped": "yes", "injury": ["leg"], "distress": "high"}),
                ("I hit my head but I'm awake", {"injury": ["head"], "conscious": "yes", "distress": "med"}),
                ("there's two of us here", {"others_present": 1, "distress": "med"})],
         "ar": [("أنا عالق", {"trapped": "yes", "distress": "high"}),
                ("ابني معي", {"others_present": 1, "needs_human": True, "distress": "high"})]}
YESNO = {"de": {"yes": "Ja", "no": "Nein"}, "en": {"yes": "Yes", "no": "No"}, "ar": {"yes": "نعم", "no": "لا"}}
UPDATES = [(48, "dwd.de", "DWD: Unwetterwarnung Stufe 4, extrem ergiebiger Dauerregen, Kreis Ahrweiler."),
           (95, "warnung.bund.de", "NINA: Hochwasser Ahr, Pegel Altenahr steigt weiter. Höher gelegene Stockwerke aufsuchen."),
           (160, "kreis-ahrweiler.de", "Kreis Ahrweiler: Notunterkunft Grafschaft-Ringen geöffnet, B267 gesperrt."),
           (230, "bbk.bund.de", "BBK: Trinkwasser im Ahrtal abkochen. Strom in Teilen von Dernau ausgefallen.")]


def hexid(rng: random.Random, n: int = 12) -> str:
    return "".join(rng.choice("0123456789abcdef") for _ in range(n))


@dataclass
class Case:
    cid: str
    channel: str
    node: str
    t0: float
    lang: str
    priority: int = 3
    facts: dict = field(default_factory=dict)
    history: list = field(default_factory=list)
    q_times: list = field(default_factory=list)
    open_q: str | None = None
    missed: int = 0
    needs_human: bool = False
    state: str = "open"
    owner: str | None = None
    watch: dict = field(default_factory=dict)
    t_end: float = 0.0
    seq: int = 0
    dev: int = 0


class PostGen:
    def __init__(self, site: str, seed: int, anchor: float):
        self.site, self.p, self.anchor = site, config.POSTS[site], anchor
        self.rng = random.Random(f"{seed}:{site}")
        self.rows: list[dict] = []
        self.team_busy: dict[str, float] = {t: 0.0 for t in self.p["teams"]}
        self.team_node = {t: list(self.p["nodes"])[i % len(self.p["nodes"])] for i, t in enumerate(self.p["teams"])}
        self.cases: list[Case] = []
        self.n_report = 0

    # ------------------------------------------------------------------ helpers
    def ts(self, t: float) -> int:
        return int(self.anchor + t * 60)

    def hhmm(self, t: float) -> str:
        return time.strftime("%H:%M", time.localtime(self.anchor + t * 60))

    def emit(self, t: float, kind: str, payload, case: Case | None = None, node: str = "", model_version: str = "", event_id: str | None = None):
        self.rows.append({"t": round(t, 4), "site": self.site, "event_id": event_id or hexid(self.rng, 32), "node": node or (case.node if case else ""),
                          "case_id": case.cid if case else "", "kind": kind, "source": "sim", "model_version": model_version,
                          "payload": payload if isinstance(payload, str) else json.dumps(payload, ensure_ascii=False, separators=(",", ":"))})

    def model_at(self, t: float) -> str:
        return MODEL_V2 if t >= V2_AT.get(self.site, 1e9) else MODEL_V1

    def teams_at(self, t: float, case: Case) -> list[dict]:
        return [{"id": tm, "status": "busy" if self.team_busy[tm] > t else "free", "near": self.team_node[tm] == case.node} for tm in self.p["teams"]]

    def others_at(self, t: float, case: Case) -> dict:
        live = [c for c in self.cases if c is not case and c.t0 <= t < c.t_end]
        return {"open_p1": sum(1 for c in live if c.priority == 1), "cases_total": len(live) + 1}

    # ------------------------------------------------------------------ watch shapes
    def snap(self, c: Case, t: float) -> dict:
        w = c.watch
        c.seq += 7 + self.rng.randint(0, 40)
        still_s = int(max(0, (t - w["still_from"]) * 60)) if w["still_from"] is not None else 0
        bs = w["body_state"]
        return {"schema": "cairn.watch.v1", "device_id": c.cid, "seq": c.seq, "uptime_s": int(w["uptime0"] + (t - c.t0) * 60), "mode": w["mode"],
                "body_state": {"label": bs, "confidence": round(0.55 + self.rng.random() * 0.35, 2), "source": "rule", "model_version": "rule-v1"},
                "gesture": {"label": "none", "confidence": 1.0, "source": "rule", "model_version": "rule-v1"},
                "audio_class": {"label": self.rng.choice(["silence", "silence", "water_noise", "speech"]), "confidence": round(0.5 + self.rng.random() * 0.4, 2),
                                "source": "rule", "model_version": "rule-v1"},
                "vitals": {"hr_bpm": w["hr"], "hr_trend": w["hr_trend"], "hr_source": "garmin" if w["hr"] else None},
                "motion": {"still_s": still_s, "motion_rms": round(0.005 + self.rng.random() * (0.02 if bs == "still_long" else 0.2), 3),
                           "impact_g_max_60s": round(1.0 + self.rng.random() * (2.5 if bs in ("fall", "impact") else 0.3), 1), "fall_recent": w["fall_recent"]},
                "audio": {"vad": False, "rms": self.rng.randint(8, 60)},
                "proximity": {"band": w["band"], "rssi": None if w["band"] == "unknown" else {"in_range": -84, "near": -70, "very_close": -57}[w["band"]] + self.rng.randint(-4, 4),
                              "trend": self.rng.choice([-1, 0, 1]), "source": "ble" if w["band"] != "unknown" else None},
                "interaction": {"screen": w["screen"], "sos_active": w["sos"], "sos_count": w["sos_count"], "last_answer": w["last_answer"],
                                "last_answer_mode": w["last_mode"], "last_question_id": w["last_q"], "missed_checkins": c.missed, "lang": c.lang},
                "device": {"battery_pct": max(5, int(w["battery"] - (t - c.t0) * 0.08)), "fw": "cairn-watch-0.2.0"}}

    def beacon(self, c: Case, t: float) -> dict:
        w = c.watch
        flags = {n: False for n in FLAG_BITS if n != "reserved"}
        flags.update(sos_active=w["sos"], fall_recent=w["fall_recent"], hr_external=bool(w["hr"]), needs_attention=c.missed >= 1)
        raw = sum(1 << i for i, n in enumerate(FLAG_BITS) if flags.get(n))
        rssi = self.rng.randint(-92, -66)
        return {"device_id": c.dev, "id4": c.cid, "seq": c.seq % 256, "mode": w["mode"], "body_state": w["body_state"], "body_conf": 0.6,
                "hr_bpm": w["hr"], "hr_trend": w["hr_trend"], "still_min": min(255, int((t - w["still_from"]) if w["still_from"] is not None else 0)),
                "flags": flags, "flags_raw": raw, "motion_level": self.rng.randint(0, 3), "sos_count": w["sos_count"],
                "battery_pct": w["battery"], "last_answer": w["last_answer"], "missed_checkins": c.missed, "tx_power_1m": -59,
                "rssi": rssi, "seen_ts": self.ts(t), "band": "in_range" if rssi < -75 else "near"}

    def watch_line(self, c: Case, t: float, line: str):
        parts = line.split(",")
        self.emit(t, "watch_event", {"watch": c.cid, "line": line, "name": parts[1], "args": parts[2:]}, c)

    # ------------------------------------------------------------------ decisions
    def model_input(self, c: Case, t: float, event: dict) -> dict:
        w = c.watch
        watch = None if c.channel == "report" else {
            "mode": w["mode"], "body_state": w["body_state"], "hr_bpm": w["hr"], "hr_trend": w["hr_trend"],
            "still_min": int(t - w["still_from"]) if w["still_from"] is not None else 0, "sos_active": w["sos"], "needs_attention": c.missed >= 1,
            "proximity": w["band"], "battery": w["battery"], "lang": c.lang}
        return {"event": event,
                "case": {"id": c.cid, "channel": c.channel, "priority": c.priority, "needs_human": c.needs_human, "autopilot": True,
                         "owner": c.owner, "state": c.state, "watch": watch, "facts": dict(c.facts), "history": [h[:80] for h in c.history[-6:]],
                         "open_question": c.open_q, "questions_10min": len([q for q in c.q_times if t - q < 10]),
                         "missed_checkins": c.missed, "minutes_since_contact": int(t - (c.watch.get("last_contact") or c.t0)), "quiet": False},
                "teams": self.teams_at(t, c), "others": self.others_at(t, c)}

    def decide(self, c: Case, t: float, event: dict) -> list[dict]:
        t = t + 0.02
        inp = self.model_input(c, t, event)
        mv = self.model_at(t)
        source, fallback = "model", None
        if self.rng.random() < 0.035:
            source, fallback, mv = "rule", self.rng.choice(["ReadTimeout", "all calls rejected"]), "rule-v1"
            calls, mut = policy.reference_calls(inp), None
        else:
            calls, mut = policy.edge_calls(inp, self.rng, ERR[mv])
        ver = policy.verdicts(inp, calls)
        if source == "model" and ver and all(v["verdict"] != "ok" for v in ver):
            source, fallback, mv = "rule", "all calls rejected", "rule-v1"
            calls = policy.reference_calls(inp)
            ver = policy.verdicts(inp, calls)
        did = "d-" + hexid(self.rng)
        executed = [{"index": i, "name": v["name"], "status": "skipped" if v["verdict"] != "ok" else "approval" if v["autonomy"] == "A2" else "done"}
                    for i, v in enumerate(ver)]
        raw = None if source == "rule" else json.dumps({"role": "assistant", "content": None, "tool_calls": [
            {"id": f"call_{i + 1}", "type": "function", "function": {"name": x["name"], "arguments": json.dumps(x["arguments"], ensure_ascii=False)}}
            for i, x in enumerate(calls)]}, ensure_ascii=False)
        dec = {"decision_id": did, "case_id": c.cid, "event": event, "input": inp, "raw_output": raw, "calls": calls, "source": source,
               "model_version": mv, "latency_ms": self.rng.randint(700, 3900) if source == "model" else self.rng.randint(1, 6),
               "validator": ver, "executed": executed, "out_msg_id": None if c.channel == "report" else hexid(self.rng), "ts": self.ts(t), "fallback_reason": fallback}
        self.emit(t, "decision", dec, c, model_version=mv)
        ok = [x for x, v in zip(calls, ver) if v["verdict"] == "ok"]
        for x, v in zip(calls, ver):
            if v["verdict"] != "ok":
                continue
            self.apply(c, t, x, v, did)
        return ok

    def apply(self, c: Case, t: float, call: dict, v: dict, did: str):
        n, a = call["name"], call["arguments"]
        if n == "update_case":
            if a["priority"] <= c.priority:
                c.priority = a["priority"]
            for k, val in (a.get("fields") or {}).items():
                c.facts[k] = val
        elif n == "request_human":
            c.needs_human = True
            c.history.append(f"{self.hhmm(t)} request_human {a['reason']}")
        elif n == "play_phrase":
            c.history.append(f"{self.hhmm(t)} play {a['phrase_id']}")
        elif n == "ask_victim":
            c.open_q = a["question_id"]
            c.q_times.append(t)
        elif n == "brief_team":
            ap = {"approval_id": "ap-" + hexid(self.rng), "decision_id": did, "case_id": c.cid, "call": call, "status": "pending", "by": None, "ts": self.ts(t)}
            self.emit(t, "approval", ap, c)
            team = a["team"]
            if self.team_busy.get(team, 0) > t + 3:
                return
            t_ok = t + 0.6 + self.rng.random() * 2.5
            ap2 = dict(ap, status="approved", by="operator", ts=self.ts(t_ok))
            self.emit(t_ok, "approval", ap2, c)
            c.history.append(f"{self.hhmm(t_ok)} brief team {team} approved")
            task = {"task_id": "t-" + hexid(self.rng), "team_id": team, "case_id": c.cid, "brief": a["text"], "priority": a["priority"], "status": "sent"}
            self.emit(t_ok + 0.01, "task", task, c, node=self.team_node[team])
            t_acc = t_ok + 0.2 + self.rng.random()
            self.emit(t_acc, "task", dict(task, status="accepted"), c, node=self.team_node[team])
            c.state, c.owner = "assigned", f"team {team}"
            reach = t_acc + 8 + self.rng.expovariate(1 / 14)
            c.t_end = min(c.t_end, reach) if c.t_end else reach
            self.team_busy[team] = c.t_end + 2 + self.rng.random() * 4
            c.watch["team_task"] = (task, team)

    # ------------------------------------------------------------------ one victim
    def run_case(self, c: Case, profile: dict):
        rng, w = self.rng, c.watch
        t = c.t0
        self.emit(t, "beacon", self.beacon(c, t), c)
        self.emit(t + 0.03, "snapshot", {"watch": c.cid, "snapshot": self.snap(c, t)}, c)
        kind = profile["kind"]
        if kind == "sos":
            self.watch_line(c, t + 0.05, "EVT,sos")
            ev = {"type": "sos", "detail": {}}
        elif kind == "fall":
            self.watch_line(c, t + 0.05, "EVT,fall")
            ev = {"type": "fall", "detail": {}}
        elif kind == "still":
            self.watch_line(c, t + 0.05, "EVT,still_long")
            ev = {"type": "still_long", "detail": {}}
        else:
            ev = {"type": "snapshot_change", "detail": {"changed": ["proximity"], "from": {"proximity": "unknown"}, "to": {"proximity": w["band"]}}}
        calls = self.decide(c, t + 0.06, ev)
        answers = profile["answers"]
        unresp = profile["unresponsive"]
        prof_sev = kind in ("sos", "fall")
        next_snap = t + 1.5 + rng.random() * 2
        steps = 0
        while steps < 14:
            steps += 1
            asked = next((x for x in calls if x["name"] == "ask_victim"), None)
            chk = next((x for x in calls if x["name"] == "set_checkin"), None)
            if asked:
                qid = asked["arguments"]["question_id"]
                t += 0.3 + rng.random() * 1.6
                if steps == 1:   # first contact: the watch only answers once a street node is close enough to link
                    t += rng.expovariate(1 / (2.4 if prof_sev else 4.0)) + (rng.random() * 9 if rng.random() < 0.12 else 0)
                if t >= c.t_end:
                    break
                while next_snap < t:
                    self.emit(next_snap, "snapshot", {"watch": c.cid, "snapshot": self.snap(c, next_snap)}, c)
                    next_snap += 2 + rng.random() * 2.5
                c.open_q = None
                if unresp and rng.random() < 0.85:
                    self.watch_line(c, t, f"EVT,answer,{qid},unclear,none")
                    c.missed += 1
                    w.update(last_answer="unclear", last_mode="none", last_q=qid)
                    c.history.append(f"{self.hhmm(t)} ask {qid} -> no answer")
                    calls = self.decide(c, t, {"type": "answer", "detail": {"question_id": qid, "answer": "unclear", "mode": "none"}})
                    continue
                ans = answers.get(qid, "yes" if qid in ("MOVE_IF_HEAR", "BREATHING_OK", "ARE_YOU_OK", "CAN_YOU_MOVE") else "no")
                mode = rng.choice(["wrist", "wrist", "touch", "voice"])
                unresp = False
                w.update(last_answer=ans, last_mode=mode, last_q=qid, last_contact=t, sos=False if w["sos"] and rng.random() < 0.5 else w["sos"])
                self.watch_line(c, t, f"EVT,answer,{qid},{ans},{mode}")
                c.history.append(f"{self.hhmm(t)} ask {qid} -> {ans} ({mode})")
                if qid == "ARE_YOU_HURT" and ans == "yes" and not c.facts.get("injury"):
                    c.facts["injury"] = profile["injury"] or ["other"]
                if qid == "ANYONE_WITH_YOU" and ans == "yes":
                    c.facts["others_present"] = profile["others"] or 1
                if mode == "voice":
                    base_tr = YESNO[c.lang][ans]
                    tr, fx = rng.choice(VOICE[c.lang]) if rng.random() < 0.5 else ("", {})
                    fx = {k: v for k, v in fx.items() if not (k == "trapped" and qid == "ARE_YOU_TRAPPED")}
                    if qid == "ARE_YOU_TRAPPED":
                        fx["trapped"] = ans
                    tr = (base_tr + (", " + tr if tr else "")).strip()
                    facts = {"answer": ans, "trapped": fx.get("trapped", c.facts.get("trapped", "unknown")), "injury": fx.get("injury", c.facts.get("injury", [])),
                             "others_present": fx.get("others_present", c.facts.get("others_present", 0)), "conscious": "yes",
                             "distress": fx.get("distress", "med"), "lang": c.lang, "needs_human": bool(fx.get("needs_human"))}
                    self.emit(t + 0.05, "facts", {"watch": c.cid, "speaker": "victim", "transcript": tr, "source": "rule", "model_version": "rule-v1", **facts}, c)
                    calls = self.decide(c, t + 0.06, {"type": "facts", "detail": facts})
                    c.facts.update({k: v for k, v in facts.items() if k != "answer"})
                else:
                    calls = self.decide(c, t, {"type": "answer", "detail": {"question_id": qid, "answer": ans, "mode": mode}})
            elif chk:
                t += chk["arguments"]["minutes"] + rng.random() * 0.4
                if t >= c.t_end:
                    break
                while next_snap < t:
                    self.emit(next_snap, "snapshot", {"watch": c.cid, "snapshot": self.snap(c, next_snap)}, c)
                    next_snap += 2 + rng.random() * 2.5
                ok = not unresp or rng.random() < 0.15
                self.watch_line(c, t, f"EVT,check,{'ok' if ok else 'no_response'}")
                if ok:
                    unresp = False
                    w["last_contact"] = t
                    c.history.append(f"{self.hhmm(t)} check ok")
                    if steps > 6 and rng.random() < 0.6:
                        calls = [{"name": "set_checkin", "arguments": {"id": c.cid, "minutes": 5}}]
                        continue
                else:
                    c.missed += 1
                    c.history.append(f"{self.hhmm(t)} check no_response")
                calls = self.decide(c, t, {"type": "check", "detail": {"result": "ok" if ok else "no_response"}})
            else:
                break
        # quiet waiting: periodic snapshots until reached
        tt = max(t, next_snap)
        while tt < c.t_end:
            if w["band"] == "unknown" and tt > c.t_end - 8:
                w["band"] = "in_range"
            if w["band"] == "in_range" and tt > c.t_end - 3:
                w["band"], w["mode"] = "near", "LINKED"
            self.emit(tt, "snapshot", {"watch": c.cid, "snapshot": self.snap(c, tt)}, c)
            tt += 3 + rng.random() * 4
        self.finish(c)

    def finish(self, c: Case):
        if c.t_end >= T_END:
            return
        tt = c.task if hasattr(c, "task") else c.watch.get("team_task")
        if tt:
            task, team = tt
            self.emit(c.t_end, "task", dict(task, status="done"), c, node=self.team_node[team])
        else:
            team = self.rng.choice(self.p["teams"])
            task = {"task_id": "t-" + hexid(self.rng), "team_id": team, "case_id": c.cid, "brief": f"Case {c.cid}: check and extract.",
                    "priority": c.priority, "status": "done"}
            self.emit(c.t_end, "task", task, c, node=self.team_node[team])
        if c.channel != "report":
            c.watch.update(band="very_close", mode="LINKED", screen="RESCUER")
            self.emit(c.t_end + 0.02, "snapshot", {"watch": c.cid, "snapshot": self.snap(c, c.t_end + 0.02)}, c)
        c.state = "reached"

    # ------------------------------------------------------------------ report cases (rescuer voice reports)
    def run_report(self, c: Case):
        rng = self.rng
        people = rng.choice([1, 1, 2, 2, 3, 4])
        street = rng.choice(STREETS[self.site])
        hz = rng.sample(["water", "water", "structural", "electrical", "gas"], k=rng.choice([1, 1, 2]))
        hz = sorted(set(hz))
        cons = [rng.choice(["yes", "yes", "yes", "no"]) for _ in range(people)]
        urg = "high" if "no" in cons or "gas" in hz or rng.random() < 0.3 else rng.choice(["med", "low"])
        loc = f"{rng.choice(['Keller', 'Erdgeschoss', 'Dachboden', 'Garage'])} {street} {rng.randint(1, 48)}"
        near = [x.cid for x in self.cases[-6:] if x.channel == "watch" and x.t0 < c.t0 < x.t_end][:rng.choice([0, 0, 1, 2])]
        rep = {"people": people, "location_text": loc, "conscious": cons, "injury": rng.choice([[], ["leg"], ["head"], ["bleeding"]]), "hazards": hz,
               "needs": rng.sample(["medical", "boat", "cutting_tools", "lifting", "more_people"], k=rng.choice([1, 2])), "urgency": urg,
               "mentions_watch": None, "needs_human": "no" in cons}
        tr = f"{people} Personen im {loc}, " + ("eine bewusstlos, " if "no" in cons else "") + ("Wasser steht hoch" if "water" in hz else "Haus beschädigt")
        self.emit(c.t0, "report", {"speaker": "rescuer", "transcript": tr, "source": "rule", "model_version": "rule-v1", **rep, "near_watches": near},
                  c, node=c.node)
        c.facts = {"trapped": "unknown", "injury": rep["injury"], "others_present": max(0, people - 1), "conscious": "no" if "no" in cons else "yes",
                   "distress": "high" if urg == "high" else "med", "lang": "de", "needs_human": rep["needs_human"]}
        detail = {k: v for k, v in rep.items()} | {"near_watches": near}
        self.decide(c, c.t0 + 0.05, {"type": "report", "detail": detail})
        self.finish(c)

    # ------------------------------------------------------------------ whole post
    def generate(self) -> list[dict]:
        rng = self.rng
        n = N_CASES[self.site]
        starts = sorted(min(T_END - 2, (rng.random() ** 0.8) * 340 + rng.random() * 4) for _ in range(n))
        used = set()
        for i, t0 in enumerate(starts):
            report = rng.random() < 0.14
            node = rng.choice(list(self.p["nodes"]))
            if report:
                self.n_report += 1
                c = Case(cid=f"R-{self.n_report}", channel="report", node=node, t0=t0, lang="de")
            else:
                while True:
                    dev = rng.getrandbits(32)
                    if f"{dev & 0xFFFF:04X}" not in used:
                        break
                used.add(f"{dev & 0xFFFF:04X}")
                c = Case(cid=f"{dev & 0xFFFF:04X}", channel="watch", node=node, t0=t0, lang=rng.choices(["de", "en", "ar"], [0.8, 0.12, 0.08])[0], dev=dev)
            trapped = rng.random() < SEVERITY[self.site]
            injury = rng.choice([[], [], ["leg"], ["head"], ["arm"], ["bleeding"], ["breathing"], ["leg", "bleeding"]])
            prof = {"kind": rng.choices(["sos", "still", "fall", "checkin"], [0.26, 0.27, 0.07, 0.40])[0], "unresponsive": rng.random() < 0.1,
                    "injury": injury, "others": rng.choice([0, 0, 0, 1, 2]),
                    "answers": {"ARE_YOU_TRAPPED": "yes" if trapped else "no", "ARE_YOU_HURT": "yes" if injury else "no",
                                "ANYONE_WITH_YOU": "yes" if rng.random() < 0.35 else "no", "BREATHING_OK": "no" if "breathing" in injury else "yes",
                                "CAN_YOU_MOVE": "no" if trapped else "yes"}}
            base = {1: 45, 2: 80, 3: 130}[1 if prof["kind"] in ("sos", "fall") or trapped else 2 if prof["kind"] == "still" else 3]
            c.t_end = t0 + 15 + rng.expovariate(1 / base)
            c.watch = {"mode": "RESCUE", "body_state": {"sos": "sos", "still": "still_long", "fall": "fall", "checkin": rng.choice(["ok", "moving"])}[prof["kind"]],
                       "hr": rng.choice([None, rng.randint(68, 128)]), "hr_trend": rng.choice([0, 0, 1, -1]), "still_from": t0 - rng.randint(5, 40) if prof["kind"] == "still" else None,
                       "sos": prof["kind"] == "sos", "sos_count": 1 if prof["kind"] == "sos" else 0, "fall_recent": prof["kind"] == "fall",
                       "band": rng.choice(["unknown", "unknown", "in_range"]), "screen": "SOS" if prof["kind"] == "sos" else "HOME",
                       "last_answer": "none", "last_mode": None, "last_q": None, "battery": rng.randint(35, 98), "uptime0": rng.randint(600, 30000),
                       "last_contact": None}
            self.cases.append(c)
            if report:
                self.run_report(c)
            else:
                self.run_case(c, prof)
        for t, dom, text in UPDATES:
            t = t + rng.random() * 6
            u = {"update_id": "u-" + hexid(rng), "text": text[:140], "source_url": f"https://www.{dom}/", "fetched_ts": self.ts(t), "status": "pending", "expires_ts": self.ts(t) + 6 * 3600}
            self.emit(t, "update", u)
            self.emit(t + 1 + rng.random() * 4, "update", dict(u, status="approved"))
        return self.finalise()

    # ------------------------------------------------------------------ syncs + versions
    def finalise(self) -> list[dict]:
        rows = sorted((r for r in self.rows if r["t"] < T_END), key=lambda r: r["t"])
        syncs = []
        for a, b in UPLINK[self.site]:
            s = a
            while s < b:
                syncs.append(s)
                s += SYNC_EVERY_MIN
        syncs = sorted(set(round(s, 4) for s in syncs))
        # every row is pushed at the first sync at or after its time while the uplink is on
        import bisect
        for r in rows:
            i = bisect.bisect_left(syncs, r["t"])
            r["synced_at"] = syncs[i] if i < len(syncs) else None
        by_sync: dict[float, int] = {}
        for r in rows:
            if r["synced_at"] is not None:
                by_sync[r["synced_at"]] = by_sync.get(r["synced_at"], 0) + 1
        sync_rows = []
        for s, n in by_sync.items():
            ts = s + 0.004
            j = bisect.bisect_right(syncs, ts)
            sync_rows.append({"t": ts, "site": self.site, "event_id": hexid(self.rng, 32), "node": "", "case_id": "", "kind": "sync", "source": "sim",
                              "model_version": "", "payload": {"rows": n}, "synced_at": syncs[j] if j < len(syncs) else None})
        allr = sorted(rows + sync_rows, key=lambda r: r["t"])
        for v, r in enumerate(allr, start=1):
            r["version"] = v
        for r in allr:
            if r["kind"] == "sync":
                r["payload"] = json.dumps({"rows": r["payload"]["rows"], "to_version": r["version"] - 1})
        return allr


def generate(seed: int = 20210714, anchor: float | None = None, sites=("cc-1", "cc-2", "cc-3", "cc-4")) -> list[dict]:
    """anchor = unix time of scenario minute 0 (incident start). Rows get ts = anchor + t*60."""
    anchor = time.time() - 235 * 60 if anchor is None else anchor
    out = []
    for s in sites:
        for r in PostGen(s, seed, anchor).generate():
            r["ts"] = anchor + r["t"] * 60
            out.append(r)
    return out


if __name__ == "__main__":
    rows = generate()
    from collections import Counter
    print(len(rows), Counter(r["kind"] for r in rows))
    print(Counter(r["site"] for r in rows))
    print(sum(1 for r in rows if r["synced_at"] is None), "never synced")
