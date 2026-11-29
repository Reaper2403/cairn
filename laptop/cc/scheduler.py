"""Scheduler, 1 s tick (COMMAND §11)."""
from __future__ import annotations

import asyncio
import time

from . import config, executor


async def run(hub):
    while True:
        try:
            await tick(hub)
        except Exception as e:
            hub.note(f"scheduler error: {e!r}")
        await asyncio.sleep(1)


async def tick(hub, now: float | None = None):
    now = time.time() if now is None else now
    unattended_p1(hub, now)
    for c in hub.store.cases():
        changed = False
        # open question expiry → unanswered_q
        if not c.get("autopilot", True):
            continue  # a human owns this case: no AI check-ins or question expiry until it is given back
        oq = c.get("open_question")
        if oq and now - (oq.get("sent_ts") or 0) >= config.QUESTION_TTL_S:
            c["open_question"] = None
            c["unanswered_q"] = (c.get("unanswered_q") or 0) + 1
            executor.add_history(c, f"no answer to {oq.get('qid')}", now)
            changed = True
            if not c.get("next_checkin_ts"):  # keep contact attempts going (P1: 1 min, else 2 min)
                c["next_checkin_ts"] = int(now + 60 * (1 if c.get("priority") == 1 else 2))
            if c["unanswered_q"] >= 2 and c.get("state") != "closed":
                stopped_responding(hub, c, "no answer to 2 questions")
        q = [t for t in c.get("q_times") or [] if now - t < 600]
        if len(q) != len(c.get("q_times") or []):
            c["q_times"], c["questions_10min"], changed = q, len(q), True
        # check-ins
        nxt = c.get("next_checkin_ts")
        if nxt and now >= nxt:
            c["next_checkin_ts"], c["last_checkin_ts"] = None, int(now)
            if c.get("q_since_checkin"):
                c["missed_checkins"] = (c.get("missed_checkins") or 0) + 1
            changed = True
            hub.store.save_case(c)
            if c["missed_checkins"] >= 2:
                stopped_responding(hub, c, "missed 2 check-ins")
            hub.coordinator.enqueue(c["case_id"], {"type": "checkin_due", "detail": {"missed_checkins": c["missed_checkins"]}})
        # lost watch
        if c.get("channel") in ("watch", "virtual", "sim") and not c.get("lost") and now - (c.get("last_seen_ts") or now) > config.LOST_S:
            c["lost"], changed = True, True
            executor.add_history(c, "watch lost (no data 120 s)", now)
        if changed:
            hub.store.save_case(c)
            hub.dash_dirty()
    # approvals expire
    for ap in hub.store.all("approval"):
        if ap["status"] == "pending" and now - ap["ts"] >= config.APPROVAL_TTL_S:
            executor.decide_approval(hub, ap["approval_id"], False, by="timeout", status="expired")
    # re-alert unacked P1 items
    for a in hub.store.all("alert"):
        c = hub.store.case(a["case_id"])
        if not a.get("acked") and c and c.get("priority") == 1 and now - (a.get("last_alert_ts") or 0) >= config.REALERT_S:
            a["last_alert_ts"] = int(now)
            hub.store.put("alert", a)
            hub.dash_event({"t": "alert", "case_id": a["case_id"], "reason": a["reason"], "kind": a["kind"], "realert": True, "priority": 1})
    # seq gaps
    for link in list(hub.links.values()):
        for m in link.orderer.flush_expired(now):
            if m.get("type") != "ack":
                await hub.process(link, m)
        while link.orderer.gaps:
            g = link.orderer.gaps.pop(0)
            hub.note(f"seq_gap {link.node} {g[0]}..{g[1]} skipped")
            hub.log.log("sync", {"seq_gap": g}, node=link.node, source="cc")
    # outboxes: drop old tool_calls while offline (re-plan on reconnect), retry while online
    for node, ob in hub.outboxes.items():
        if node not in hub.links:
            for env in ob.drop_stale_tool_calls(config.TOOL_CALLS_MAX_AGE_S, now):
                c = hub.store.case(env["payload"].get("watch"))
                if c:
                    c["replan"] = True
                    hub.store.save_case(c)
        else:
            await hub.flush_outbox(node)
    # case_view
    for node in list(hub.links):
        hub.push_case_view(node)


def stopped_responding(hub, c: dict, why: str):
    """A1: raise to P1, alert, request_human (§11)."""
    if c.get("priority") != 1:
        c["priority"], c["reason"] = 1, "not responding"
    c["needs_human"], c["human_reason"] = True, "not responding"
    executor.add_history(c, f"stopped responding ({why})")
    hub.store.save_case(c)
    executor.raise_alert(hub, c, "stopped_responding", f"not responding: {why}")


def unattended_p1(hub, now: float):
    """Every 30 s: a free team and an open P1 with no team and no pending team proposal → re-plan that case (proposal needs OK)."""
    if now - getattr(hub, "_last_unattended", 0) < 30:
        return
    hub._last_unattended = now
    free = [t for t in hub.store.all("team") if t.get("status") == "free"]
    if not free:
        return
    pending = {a["case_id"] for a in hub.store.all("approval") if a["status"] == "pending" and a["call"]["name"] == "brief_team"}
    cands = sorted([c for c in hub.store.cases() if c.get("priority") == 1 and c.get("state") == "open" and not c.get("has_task")
                    and c["case_id"] not in pending], key=lambda c: c.get("created_ts") or 0)
    if cands:
        hub.coordinator.enqueue(cands[0]["case_id"], {"type": "team_free", "detail": {"team": str(free[0]["team_id"])}})
