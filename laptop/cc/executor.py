"""Executor (COMMAND §8, §8.1): A0/A1 apply + route down, A2 → approvals; approval outcomes; alerts."""
from __future__ import annotations

import time

from . import config
from .store import new_id


def hhmm(ts: float | None = None) -> str:
    return time.strftime("%H:%M", time.localtime(ts or time.time()))


def add_history(case: dict, text: str, ts: float | None = None):
    h = case.setdefault("history", [])
    h.append(f"{hhmm(ts)} {text}"[:120])
    del h[:-200]


def watch_command(call: dict) -> str | None:
    """PHONE §6.2 mapping, for virtual and sim cases."""
    n, a = call["name"], call["arguments"]
    if n == "ask_victim":
        return f"ASK,{a['question_id']},7"
    if n == "play_phrase":
        return f"PLAY,{a['phrase_id']}"
    return None


def journey(case: dict, step: str, by: str, text: str = "", hq_id: str | None = None):
    """Trace of one case across hops (phone → post → HQ), shared with HQ via /api/hq_feed. One entry per (step, text)."""
    j = case.setdefault("journey", [])
    if any(e["step"] == step and e.get("text") == text for e in j) and step in ("found", "triaged", "escalated"):
        return
    j.append({"step": step, "ts": int(time.time()), "by": by, "text": text, **({"hq_id": hq_id} if hq_id else {})})
    del j[:-30]


def raise_alert(hub, case: dict, kind: str, reason: str):
    now = int(time.time())
    if not any(e["step"] == "escalated" for e in case.get("journey") or []):
        journey(case, "escalated", "local AI", f"to section leader: {reason}")
        hub.store.save_case(case)
    for a in hub.store.all("alert"):
        if a["case_id"] == case["case_id"] and not a.get("acked"):  # one alert per case; newest reason wins
            a.update(reason=reason, kind=kind, ts=now, last_alert_ts=now, priority=case.get("priority"))
            hub.store.put("alert", a)
            hub.dash_event({"t": "alert", "case_id": case["case_id"], "reason": reason, "kind": kind, "priority": case.get("priority")})
            return
    hub.store.put("alert", {"alert_id": new_id("al-"), "case_id": case["case_id"], "kind": kind, "reason": reason,
                            "ts": now, "acked": False, "last_alert_ts": now, "priority": case.get("priority")})
    hub.dash_event({"t": "alert", "case_id": case["case_id"], "reason": reason, "kind": kind, "priority": case.get("priority")})


def apply_call(hub, case: dict, call: dict, autonomy: str, now: float, by: str = "local AI (model)"):
    n, a = call["name"], call["arguments"]
    if n == "update_case":
        prev = case.get("priority")
        if isinstance(prev, int) and a["priority"] < prev and any(e["step"] == "triaged" for e in case.get("journey") or []):
            journey(case, "priority", by, f"priority raised to P{a['priority']}" + (f" · {a['reason']}" if a.get("reason") else ""))
        case["priority"] = a["priority"]
        if "reason" in a:
            case["reason"] = a["reason"]
        if a.get("fields"):
            merge_facts(case, a["fields"])
        if a["priority"] == 1 and prev != 1:
            raise_alert(hub, case, "p1", a.get("reason") or "raised to P1")
    elif n == "request_human":
        case["needs_human"], case["human_reason"] = True, a["reason"]
        raise_alert(hub, case, "human", a["reason"])
    elif n == "play_phrase":
        case["last_phrase_ts"] = now
        add_history(case, f"play {a['phrase_id']}", now)
    elif n == "ask_victim":
        case["open_question"] = {"qid": a["question_id"], "sent_ts": int(now)}
        case.setdefault("q_last", {})[a["question_id"]] = int(now)
        case["q_times"] = [t for t in case.get("q_times", []) if now - t < 600] + [now]
        case["questions_10min"] = len(case["q_times"])
        case["q_since_checkin"] = True
        add_history(case, f"ask {a['question_id']}", now)
    elif n == "set_checkin":
        case["next_checkin_ts"] = int(now + a["minutes"] * 60)
    elif n == "resume_autopilot":
        case["autopilot"], case["needs_human"] = True, False
        add_history(case, f"resume: {a['summary']}", now)


def merge_facts(case: dict, new: dict):
    f = case.setdefault("facts", {})
    for k, v in new.items():
        if v is None or k in ("source", "model_version", "transcript", "watch", "speaker", "answer"):
            continue
        if v == "unknown" and f.get(k) not in (None, "unknown"):
            continue
        if k == "injury" and isinstance(v, list):
            f[k] = sorted(set(f.get(k) or []) | set(v))
        else:
            f[k] = v


def execute(hub, decision: dict, case: dict, verdicts: list[dict], now: float | None = None) -> list[dict]:
    now = time.time() if now is None else now
    executed, down = [], []
    for i, v in enumerate(verdicts):
        if v["verdict"] != "ok":
            executed.append({"index": i, "name": v["call"]["name"], "status": "skipped"})
            continue
        call = v["call"]
        if v["autonomy"] == "A2" and call["name"] == "brief_team" and auto_dispatch_ok(hub, case, now):
            # auto-dispatch (A1, COMMAND §8): P1, validator passed (free team, real/sim fit, facts grounded), no other pending brief
            v["autonomy"] = "A1"
            for dv in decision.get("validator") or []:
                if dv["name"] == "brief_team":
                    dv["autonomy"] = "A1"
            a = call["arguments"]
            task = create_task(hub, case, str(a["team"]), a["text"], a.get("priority") or 1,
                               by="auto-dispatched by local AI" + (" (safety rule)" if decision.get("source") == "rule" else ""))
            if not task:
                executed.append({"index": i, "name": call["name"], "status": "skipped"})
                continue
            task["auto"] = True
            hub.store.put("task", task)
            hub.store.save_case(case)
            executed.append({"index": i, "name": call["name"], "status": "auto_dispatched", "task_id": task["task_id"]})
            continue
        if v["autonomy"] == "A2":
            dup = next((x for x in hub.store.all("approval") if x["status"] == "pending" and x["case_id"] == case["case_id"]
                        and x["call"]["name"] == call["name"]
                        and (call["name"] == "brief_team" or str(x["call"]["arguments"].get("team")) == str(call["arguments"].get("team")))), None)
            if dup:  # same proposal already waiting: update that card instead of stacking a new one
                dup["call"], dup["ts"], dup["decision_id"] = call, int(now), decision["decision_id"]  # one brief card per case; re-plan updates it
                hub.store.put("approval", dup)
                executed.append({"index": i, "name": call["name"], "status": "approval", "approval_id": dup["approval_id"]})
                continue
            ap = {"approval_id": new_id("ap-"), "decision_id": decision["decision_id"], "case_id": case["case_id"], "call": call,
                  "status": "pending", "by": None, "ts": int(now)}
            hub.store.put("approval", ap)
            hub.log.log("approval", ap, case_id=case["case_id"], node=case.get("node") or "")
            executed.append({"index": i, "name": call["name"], "status": "approval", "approval_id": ap["approval_id"]})
            continue
        apply_call(hub, case, call, v["autonomy"], now, "local AI (model)" if decision.get("source") == "model" else "safety rule")
        down.append(call)
        executed.append({"index": i, "name": call["name"], "status": "applied"})
    hub.store.save_case(case)
    route(hub, decision, case, down, executed)
    return executed


def route(hub, decision: dict, case: dict, calls: list[dict], executed: list[dict]):
    """§8.1 routing of executed A0/A1 calls."""
    if not calls:
        return
    ch = case.get("channel")
    if ch == "watch":
        if case.get("node"):
            mid = hub.send_down(case["node"], "tool_calls", {"watch": case["case_id"], "calls": calls})
            decision["out_msg_id"] = mid
            decision["out_calls"] = calls
            for e in executed:
                if e["status"] == "applied":
                    e["status"] = "sent"
    elif ch in ("virtual", "sim"):
        for c in calls:
            cmd = watch_command(c)
            if cmd:
                if ch == "virtual":
                    hub.send_virtual(case["case_id"], cmd)
                else:
                    hub.sim_command(case["case_id"], cmd)


# ---- approvals --------------------------------------------------------------------------------------------------

def decide_approval(hub, approval_id: str, approved: bool, by: str = "operator", status: str | None = None):
    ap = hub.store.get("approval", approval_id)
    if not ap or ap["status"] != "pending":
        return None
    if approved and ap["call"]["name"] == "brief_team":
        team = hub.store.get("team", str(ap["call"]["arguments"].get("team")))
        if not team or team.get("status") != "free":
            status, by = "expired", "team not free"
    ap["status"] = status or ("approved" if approved else "declined")
    ap["by"], ap["decided_ts"] = by, int(time.time())
    hub.store.put("approval", ap)
    hub.log.log("approval", ap, case_id=ap["case_id"])
    case = hub.store.case(ap["case_id"])
    if case and ap["status"] in ("approved", "declined"):
        journey(case, "decision", "you (operator)" if by == "operator" else by, f"{ap['status'].capitalize()}: {ap['call']['name'].replace('_', ' ')}")
        hub.store.save_case(case)
    call = ap["call"]
    n, a = call["name"], call["arguments"]
    if ap["status"] == "approved" and case:
        if n == "brief_team":
            create_task(hub, case, str(a["team"]), a["text"], a["priority"])
        elif n == "update_case":
            apply_call(hub, case, call, "A2", time.time(), "you (operator)")
        elif n == "merge_reports":
            other = hub.store.case(a["b"])
            if other:
                merge_facts(case, other.get("facts") or {})
                case.setdefault("merged", []).append(other["case_id"])
                other["state"] = "closed"
                other["merged_into"] = case["case_id"]
                hub.store.save_case(other)
        add_history(case, f"approval {n} approved")
        hub.store.save_case(case)
    elif case:
        add_history(case, f"approval {n} {ap['status']}")
        hub.store.save_case(case)
    if case:
        hub.coordinator.enqueue(case["case_id"], {"type": "approval", "detail": {"tool": n, "status": ap["status"]}})
    hub.dash_dirty()
    return ap


def auto_dispatch_ok(hub, case: dict, now: float) -> bool:
    if not hub.auto_dispatch or case.get("priority") != 1 or case.get("has_task"):
        return False
    if (case.get("no_auto_until") or 0) > now:  # the operator cancelled an auto-dispatch for this case
        return False
    return not any(x["status"] == "pending" and x["case_id"] == case["case_id"] and x["call"]["name"] == "brief_team"
                   for x in hub.store.all("approval"))


def create_task(hub, case: dict, team_id: str, brief: str, priority: int, by: str = "operator"):
    team = hub.store.get("team", team_id)
    if case.get("channel") == "sim" and team and not team.get("simulated"):
        hub.note(f"refused: real Team {team_id} for simulated {case['case_id']}")
        return None
    if case.get("has_task"):
        old = hub.store.get("task", case["has_task"])
        if old and old.get("status") not in ("done", "declined", "cancelled"):
            return old  # one live task per case: a re-plan never creates a second one
    task = {"task_id": new_id("t-"), "team_id": team_id, "case_id": case["case_id"], "brief": brief, "priority": priority,
            "status": "approved", "ts": int(time.time()), "by": by}
    hub.store.put("task", task)
    journey(case, "task", "you (operator)" if by == "operator" else by, f"Team {team_id} tasked")
    case["has_task"] = task["task_id"]
    case["state"] = "assigned"
    case["owner"] = case.get("owner") or f"team {team_id}"
    payload = {"task_id": task["task_id"], "team": team_id, "watch": case["case_id"], "brief": brief, "priority": priority,
               "simulated": case.get("channel") == "sim"}
    if team and team.get("simulated"):
        hub.sim_task(payload)
    elif team and team.get("node"):
        hub.send_down(team["node"], "task", payload)
    task["status"] = "sent"
    hub.store.put("task", task)
    if team:
        team.update(status="busy", task_id=task["task_id"])
        hub.store.put("team", team)
        # other pending briefs for this team are now stale: expire them (re-planned on team_free)
        for other in hub.store.all("approval"):
            oc = other["call"]
            if other["status"] == "pending" and oc["name"] == "brief_team" and (str(oc["arguments"].get("team")) == team_id or other["case_id"] == case["case_id"]):
                other.update(status="expired", by="team busy", decided_ts=int(time.time()))
                hub.store.put("approval", other)
    hub.log.log("task", task, case_id=case["case_id"], node=(team or {}).get("node") or "")
    return task


def task_ack(hub, task_id: str, status: str, note: str = ""):
    task = hub.store.get("task", task_id)
    if not task:
        return
    task["status"], task["note"] = status, note
    hub.store.put("task", task)
    hub.log.log("task", task, case_id=task["case_id"])
    team = hub.store.get("team", task["team_id"])
    case = hub.store.case(task["case_id"])
    if status in ("declined", "done") and team:
        team.update(status="free", task_id=None)
        hub.store.put("team", team)
    if case:
        if status in ("accepted", "done", "declined"):
            journey(case, status if status != "accepted" else "accepted", f"Team {task['team_id']}",
                    {"done": "victim reached", "accepted": "on the way", "declined": "declined"}[status])
        if status == "done":
            case["state"] = "reached"
            case["reason"], case["needs_human"] = "reached by team", False
            for al in hub.store.all("alert"):
                if al["case_id"] == case["case_id"] and not al.get("acked"):
                    al["acked"] = True
                    hub.store.put("alert", al)
            add_history(case, f"team {task['team_id']} reached victim")
        elif status == "declined":
            case["has_task"] = None
            case["state"] = "open"
            if case.get("owner", "") == f"team {task['team_id']}":
                case["owner"] = None
            add_history(case, f"team {task['team_id']} declined")
        elif status == "accepted":
            add_history(case, f"team {task['team_id']} accepted")
        hub.store.save_case(case)
    if status == "declined" and case:
        hub.coordinator.enqueue(case["case_id"], {"type": "approval", "detail": {"tool": "brief_team", "status": "declined"}})
    if task.get("hq_id") and hub.hqlink:
        hub.hqlink.on_task_ack(task, status)
    if status in ("declined", "done") and team:
        hub.team_free(team["team_id"])
    hub.dash_dirty()
