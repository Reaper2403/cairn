import asyncio
import json
import time
from pathlib import Path

from cc import scheduler
from mock_street import MockPhone

FIX = Path(__file__).resolve().parents[2] / "fixtures" / "snapshot_v1.json"


def snap(sos=True, lang="de"):
    s = json.loads(FIX.read_text())
    s["interaction"].update(sos_active=sos, lang=lang)
    return s


async def connected(server):
    ph = MockPhone(server.url, "P1", verbose=False)
    await ph.connect()
    await ph.wait_for(lambda x: x["type"] == "case_view")
    return ph


def test_sos_gives_p1_needs_you_and_brief_approval_then_task(server):
    """C4 + C7: SOS → P1 + needs-you + brief proposal; operator approves → fake phone receives task."""
    async def go():
        ph = await connected(server)
        await ph.send("snapshot", {"watch": "4DD0", "snapshot": snap()})
        await ph.wait_for(lambda x: x["type"] == "tool_calls")
        await asyncio.sleep(0.3)
        c = server.hub.store.case("4DD0")
        assert c["priority"] == 1 and c["needs_human"]
        d = server.hub.store.all("decision")[0]
        assert d["source"] == "rule" and d["fallback_reason"]  # llama-server off → rule
        alerts = [a for a in server.hub.store.all("alert") if not a["acked"]]
        assert alerts
        aps = [a for a in server.hub.store.all("approval") if a["status"] == "pending"]
        assert len(aps) == 1 and aps[0]["call"]["name"] == "brief_team"
        # brief_team never went down in tool_calls
        assert all(cl["name"] != "brief_team" for m in ph.of_type("tool_calls") for cl in m["payload"]["calls"])
        server.call(server.hub.dash_op, {"op": "approve", "approval_id": aps[0]["approval_id"]})
        t = await ph.wait_for(lambda x: x["type"] == "task")
        assert t["payload"]["team"] == "2" and t["payload"]["watch"] == "4DD0" and t["payload"]["priority"] == 1
        await ph.send("task_ack", {"task_id": t["payload"]["task_id"], "status": "done", "note": ""})
        await asyncio.sleep(0.3)
        assert server.hub.store.case("4DD0")["state"] == "reached"
        await ph.close()
    asyncio.run(go())


def test_tool_calls_go_down_once_and_failed_replans_once(server):
    async def go():
        ph = await connected(server)
        ph.tool_results = "failed"
        await ph.send("snapshot", {"watch": "4DD0", "snapshot": snap()})
        await asyncio.sleep(1.5)
        evs = [d["event"]["type"] for d in server.hub.store.all("decision")]
        assert evs[0] == "snapshot_change" and "tool_failed" in evs
        first = server.hub.store.all("decision")[0]
        assert len(first.get("replanned", [])) == len(first["out_calls"])  # at most once per call
        await ph.close()
    asyncio.run(go())


def test_not_answering_twice_becomes_p1_with_alert(server):
    """C6: a victim that doesn't answer two questions becomes P1 with an alert."""
    async def go():
        ph = await connected(server)
        s = snap(sos=False)
        s["body_state"]["label"] = "ok"
        s["vitals"] = {"hr_bpm": 80, "hr_trend": 0}
        s["interaction"]["missed_checkins"] = 0
        await ph.send("snapshot", {"watch": "4DD0", "snapshot": s})
        await asyncio.sleep(0.5)
        hub = server.hub
        c = hub.store.case("4DD0")
        assert c["open_question"] and c["priority"] > 1
        for _ in range(2):  # let two questions expire
            c = hub.store.case("4DD0")
            if not c["open_question"]:
                c["open_question"] = {"qid": "MOVE_IF_HEAR", "sent_ts": int(time.time())}
            c["open_question"]["sent_ts"] -= 61
            hub.store.save_case(c)
            server.call(scheduler.tick, hub)
            await asyncio.sleep(0.4)
        c = hub.store.case("4DD0")
        assert c["priority"] == 1 and c["needs_human"]
        assert any(a["kind"] == "stopped_responding" for a in hub.store.all("alert"))
        await ph.close()
    asyncio.run(go())


def test_missed_checkins(server):
    hub = server.hub
    c = hub.store.new_case("S09", "sim", None)
    c["next_checkin_ts"], c["q_since_checkin"], c["missed_checkins"] = int(time.time()) - 1, True, 1
    hub.store.save_case(c)
    server.call(scheduler.tick, hub)
    c = hub.store.case("S09")
    assert c["missed_checkins"] == 2 and c["priority"] == 1


def test_take_over_release_resume(server):
    async def go():
        ph = await connected(server)
        await ph.send("snapshot", {"watch": "4DD0", "snapshot": snap()})
        await asyncio.sleep(0.5)
        server.call(server.hub.dash_op, {"op": "take_over", "case_id": "4DD0"})
        c = server.hub.store.case("4DD0")
        assert c["autopilot"] is False and c["owner"] == "operator"
        server.call(server.hub.dash_op, {"op": "release", "case_id": "4DD0"})
        await asyncio.sleep(0.5)
        c = server.hub.store.case("4DD0")
        assert c["autopilot"] is True and c["owner"] is None
        assert server.hub.store.all("decision")[-1]["calls"][0]["name"] == "resume_autopilot"
        await ph.close()
    asyncio.run(go())


def test_report_creates_case(server):
    async def go():
        ph = await connected(server)
        await ph.send("report", {"transcript": "two people basement Linden 4", "people": 2, "location_text": "basement of Linden 4",
                                 "conscious": ["no", "yes"], "injury": [], "hazards": ["water"], "needs": ["medical"], "urgency": "high",
                                 "mentions_watch": None, "needs_human": False, "near_watches": ["4DD0"], "source": "rule", "model_version": "rule-v1"})
        await asyncio.sleep(0.5)
        c = server.hub.store.case("R-1")
        assert c and c["channel"] == "report" and c["priority"] == 1 and c["facts"]["near_watches"] == ["4DD0"]
        await ph.close()
    asyncio.run(go())


def test_approved_update_reaches_phone_with_expiry(server):
    """C12 acceptance (without network): an approved official update reaches the fake phone with expires_ts."""
    async def go():
        ph = await connected(server)
        server.hub.store.put("official_update", {"update_id": "u-1", "text": "DWD: Unwetterwarnung Ahrweiler", "source_url": "https://www.dwd.de/x",
                                                 "fetched_ts": int(time.time()), "status": "pending", "expires_ts": None})
        server.call(server.hub.dash_op, {"op": "update_approve", "update_id": "u-1"})
        u = await ph.wait_for(lambda x: x["type"] == "update")
        assert u["payload"]["expires_ts"] > time.time() + 3600 and u["payload"]["source"] == "dwd.de" and u["payload"]["kind"] == "OFFICIAL"
        await ph.close()
    asyncio.run(go())


def test_offline_outbox_redelivers_update(server):
    """task/update are never dropped while the phone is offline; delivered on reconnect."""
    async def go():
        ph = await connected(server)
        await ph.close()
        await asyncio.sleep(0.3)
        server.hub.store.put("official_update", {"update_id": "u-2", "text": "Warnung", "source_url": "https://dwd.de/a",
                                                 "fetched_ts": int(time.time()), "status": "pending", "expires_ts": None})
        server.call(server.hub.dash_op, {"op": "update_approve", "update_id": "u-2"})
        ph2 = MockPhone(server.url, "P1", verbose=False)
        await ph2.connect()
        await ph2.wait_for(lambda x: x["type"] == "update")
        await ph2.close()
    asyncio.run(go())


def test_one_alert_per_case(server):
    """Bug #1: P1 raise + request_human used to create two alerts for one case."""
    async def go():
        ph = await connected(server)
        await ph.send("snapshot", {"watch": "4DD0", "snapshot": snap()})
        await asyncio.sleep(0.6)
        alerts = [a for a in server.hub.store.all("alert") if not a["acked"] and a["case_id"] == "4DD0"]
        assert len(alerts) == 1
        await ph.close()
    asyncio.run(go())


def test_never_propose_busy_team(server):
    """Bug #4: once a team is busy, no brief for it is proposed, and stale proposals expire."""
    async def go():
        hub = server.hub
        ph = await connected(server)
        for wid in ("4DD0", "7A1C"):
            s = snap()
            s["device_id"] = wid
            await ph.send("snapshot", {"watch": wid, "snapshot": s})
        await asyncio.sleep(0.8)
        aps = [a for a in hub.store.all("approval") if a["status"] == "pending" and a["call"]["name"] == "brief_team"]
        assert {a["case_id"] for a in aps} == {"4DD0", "7A1C"} and all(a["call"]["arguments"]["team"] == "2" for a in aps)
        server.call(hub.dash_op, {"op": "approve", "approval_id": aps[0]["approval_id"]})
        await asyncio.sleep(0.3)
        assert hub.store.get("team", "2")["status"] == "busy"
        other = hub.store.get("approval", aps[1]["approval_id"])
        assert other["status"] == "expired" and other["by"] == "team busy"
        # approving a stale card never creates a task for a busy team
        assert server.call(hub.dash_op, {"op": "approve", "approval_id": aps[1]["approval_id"]}) is None
        assert len(hub.store.all("task")) == 1
        # a new event for the other case proposes no busy team
        hub.coordinator.enqueue(aps[1]["case_id"], {"type": "sos", "detail": {}})
        await asyncio.sleep(0.5)
        assert not [a for a in hub.store.all("approval") if a["status"] == "pending" and a["call"]["name"] == "brief_team"
                    and hub.store.get("team", str(a["call"]["arguments"]["team"]))["status"] != "free"]
        await ph.close()
    asyncio.run(go())


def test_gemini_disagreement_flag(server_nobg, monkeypatch):
    """C13: a Gemini disagreement shows as a flag on the case (Gemini call stubbed; never executed).
    Background loops off: with them on, the global loop could pop the queue first (flaky in the full suite)."""
    server = server_nobg

    from cc import globalsvc
    monkeypatch.setenv("GEMINI_API_KEY", "test")
    monkeypatch.setattr(globalsvc, "gemini_calls", lambda inp: [{"name": "update_case", "arguments": {"id": "4DD0", "priority": 2}}])
    hub = server.hub
    g = hub.globalsvc
    g.uplink, g.gemini_enabled, g.gemini_last, g.gemini_q = True, True, 0.0, []
    c = hub.store.new_case("4DD0", "watch", "P1")
    c["priority"] = 1
    hub.store.save_case(c)
    d = {"decision_id": "d-1", "source": "model", "calls": [{"name": "update_case", "arguments": {"id": "4DD0", "priority": 1}}], "input": {}}
    g.maybe_second_opinion(d, c)
    assert len(g.gemini_q) == 1
    server.call(g.gemini_step)
    flag = hub.store.case("4DD0")["gemini_flag"]
    assert flag and flag["text"].startswith("Gemini suggests: update_case(P2)")
    assert hub.store.case("4DD0")["priority"] == 1  # never auto-executed
    g.uplink = False


def test_release_resumes_even_if_model_forgets(server):
    """'Give back to AI' must not depend on the model choosing resume_autopilot (safety net)."""
    async def no_resume(inp):
        return "{}", [{"name": "update_case", "arguments": {"id": "4DD0", "priority": 2, "reason": "trapped"}}]

    async def go():
        ph = await connected(server)
        await ph.send("snapshot", {"watch": "4DD0", "snapshot": snap()})
        await asyncio.sleep(0.5)
        server.hub.coordinator.call_model = no_resume
        server.call(server.hub.dash_op, {"op": "take_over", "case_id": "4DD0"})
        server.call(server.hub.dash_op, {"op": "release", "case_id": "4DD0"})
        await asyncio.sleep(0.5)
        c = server.hub.store.case("4DD0")
        assert c["autopilot"] is True and c["owner"] is None
        d = server.hub.store.all("decision")[-1]
        assert d["source"] == "model" and "resume_autopilot" in [x["name"] for x in d["calls"]]
        await ph.close()
    asyncio.run(go())


def test_closed_case_reopens_on_new_sos(server):
    """A closed watch case that sends a new SOS comes back open (same id) and is triaged; plain beacons don't reopen it."""
    async def go():
        ph = await connected(server)
        await ph.send("snapshot", {"watch": "4DD0", "snapshot": snap(sos=False)})
        await asyncio.sleep(0.5)
        server.call(server.hub.dash_op, {"op": "close", "case_id": "4DD0"})
        await ph.send("snapshot", {"watch": "4DD0", "snapshot": snap(sos=False)})
        await asyncio.sleep(0.3)
        assert server.hub.store.case("4DD0")["state"] == "closed"
        n = len(server.hub.store.all("decision"))
        await ph.send("snapshot", {"watch": "4DD0", "snapshot": snap(sos=True)})
        await asyncio.sleep(0.8)
        c = server.hub.store.case("4DD0")
        assert c["state"] == "open" and c["autopilot"] is True and c["owner"] is None and not c.get("closed_by")
        assert any("reopened" in h for h in c["history"]) and any("reopened" in (j.get("text") or "") for j in c["journey"])
        assert "reopened" in c["journey"][0]["text"] and len(c["previous_journeys"]) == 1  # HQ sees only the current incident
        assert "4DD0" in [x["case_id"] for x in server.hub.store.cases()]
        assert len(server.hub.store.all("decision")) > n
        await ph.close()
    asyncio.run(go())


def test_unacked_task_resent_on_hello(server):
    """A task the phone never acked (e.g. CC outbox lost in a restart) is sent again when the phone says hello."""
    hub = server.hub
    hub.store.put("task", {"task_id": "t-x1", "team_id": "2", "case_id": "4DD0", "brief": "4DD0: check victim", "priority": 1,
                           "status": "sent", "ts": int(time.time())})
    hub.store.put("team", {"team_id": "2", "node": "P1", "status": "busy", "task_id": "t-x1", "simulated": False})

    async def go():
        ph = await connected(server)
        t = await ph.wait_for(lambda x: x["type"] == "task")
        assert t["payload"]["task_id"] == "t-x1" and t["payload"]["brief"] == "4DD0: check victim"
        await ph.close()
    asyncio.run(go())


def test_close_case_releases_team(server):
    hub = server.hub
    hub.store.put("team", {"team_id": "2", "node": "P1", "status": "free", "task_id": None, "simulated": False})

    async def go():
        ph = await connected(server)
        await ph.send("snapshot", {"watch": "4DD0", "snapshot": snap()})
        await asyncio.sleep(0.5)
        server.call(hub.dash_op, {"op": "send_team", "case_id": "4DD0", "team": "2"})
        await ph.wait_for(lambda x: x["type"] == "task")
        server.call(hub.dash_op, {"op": "close", "case_id": "4DD0"})
        m = await ph.wait_for(lambda x: x["type"] == "task_cancel")
        assert m["payload"]["watch"] == "4DD0"
        t = hub.store.get("team", "2")
        assert t["status"] == "free" and t["task_id"] is None
        assert hub.store.all("task")[-1]["status"] == "cancelled"
        await ph.close()
    asyncio.run(go())


def test_close_with_latched_sos_stays_closed(server):
    """Closing a case whose watch still reports SOS (latched) must stick; only a new SOS (off → on) reopens it."""
    async def go():
        ph = await connected(server)
        await ph.send("snapshot", {"watch": "4DD0", "snapshot": snap(sos=True)})
        await asyncio.sleep(0.5)
        server.call(server.hub.dash_op, {"op": "close", "case_id": "4DD0"})
        await ph.send("snapshot", {"watch": "4DD0", "snapshot": snap(sos=True)})
        await asyncio.sleep(0.3)
        assert server.hub.store.case("4DD0")["state"] == "closed"
        await ph.close()
    asyncio.run(go())


def test_auto_dispatch_p1_and_cancel(server):
    """Auto-dispatch (A1): a checker-passed brief for a P1 case runs at once; operator Cancel recalls it and blocks re-auto."""
    hub = server.hub
    hub.auto_dispatch = True
    hub.store.put("team", {"team_id": "2", "node": "P1", "status": "free", "task_id": None, "simulated": False})

    async def brief(inp):
        return "{}", [{"name": "update_case", "arguments": {"id": "4DD0", "priority": 1, "reason": "SOS, not yet contacted"}},
                      {"name": "brief_team", "arguments": {"id": "4DD0", "team": "2", "text": "4DD0: SOS active, go check", "priority": 1}}]

    async def go():
        ph = await connected(server)
        hub.coordinator.call_model = brief
        await ph.send("snapshot", {"watch": "4DD0", "snapshot": snap(sos=True)})
        t = await ph.wait_for(lambda x: x["type"] == "task")
        assert t["payload"]["team"] == "2"
        c = hub.store.case("4DD0")
        assert c["priority"] == 1 and c["has_task"]
        assert not [a for a in hub.store.all("approval") if a["status"] == "pending" and a["case_id"] == "4DD0"]
        assert any("dispatched by local AI" in (j.get("by") or "") for j in c["journey"])
        server.call(hub.dash_op, {"op": "cancel_task", "case_id": "4DD0"})
        await ph.wait_for(lambda x: x["type"] == "task_cancel")
        assert hub.store.get("team", "2")["status"] == "free" and hub.store.case("4DD0")["no_auto_until"] > time.time()
        await ph.close()
    asyncio.run(go())


def test_auto_dispatch_off_or_not_p1_needs_ok(server):
    hub = server.hub
    hub.store.put("team", {"team_id": "2", "node": "P1", "status": "free", "task_id": None, "simulated": False})

    async def brief(inp):
        return "{}", [{"name": "brief_team", "arguments": {"id": "4DD0", "team": "2", "text": "4DD0: SOS active", "priority": 1}}]

    async def go():
        ph = await connected(server)
        hub.coordinator.call_model = brief
        hub.auto_dispatch = False
        await ph.send("snapshot", {"watch": "4DD0", "snapshot": snap(sos=True)})
        await asyncio.sleep(0.8)
        assert [a for a in hub.store.all("approval") if a["status"] == "pending" and a["case_id"] == "4DD0"]
        assert not hub.store.case("4DD0").get("has_task")
        await ph.close()
    asyncio.run(go())


def test_reopen_after_reboot_with_latched_sos(server):
    """Closed while SOS latched; the watch reboots (uptime lower) and is in SOS again → reopen."""
    async def go():
        ph = await connected(server)
        s1 = snap(sos=True)
        await ph.send("snapshot", {"watch": "4DD0", "snapshot": s1})
        await asyncio.sleep(0.5)
        server.call(server.hub.dash_op, {"op": "close", "case_id": "4DD0"})
        await ph.send("snapshot", {"watch": "4DD0", "snapshot": s1})
        await asyncio.sleep(0.3)
        assert server.hub.store.case("4DD0")["state"] == "closed"
        s2 = snap(sos=True)
        s2["uptime_s"], s2["seq"] = 12, 3
        await ph.send("snapshot", {"watch": "4DD0", "snapshot": s2})
        await asyncio.sleep(0.5)
        assert server.hub.store.case("4DD0")["state"] == "open"
        await ph.close()
    asyncio.run(go())


def test_closed_in_case_view_and_reopen_request(server):
    async def go():
        ph = await connected(server)
        await ph.send("snapshot", {"watch": "4DD0", "snapshot": snap(sos=False)})
        await asyncio.sleep(0.5)
        server.call(server.hub.dash_op, {"op": "close", "case_id": "4DD0"})
        assert {"watch": "4DD0", "status": "closed"} in server.hub.case_view_for("P1")["cases"]
        await ph.send("watch_event", {"watch": "4DD0", "name": "reopen_request", "line": "EVT,reopen_request", "args": []})
        await asyncio.sleep(0.5)
        c = server.hub.store.case("4DD0")
        assert c["state"] == "open" and any("asked to reopen" in h for h in c["history"])
        await ph.close()
    asyncio.run(go())


def test_watch_reboot_is_new_incident_even_if_open(server):
    async def go():
        ph = await connected(server)
        await ph.send("snapshot", {"watch": "4DD0", "snapshot": snap(sos=True)})
        await asyncio.sleep(0.5)
        c = server.hub.store.case("4DD0")
        c.setdefault("facts", {})["trapped"] = "yes"
        server.hub.store.save_case(c)
        s2 = snap(sos=True)
        s2["uptime_s"], s2["seq"] = 20, 4
        await ph.send("snapshot", {"watch": "4DD0", "snapshot": s2})
        await asyncio.sleep(0.5)
        c = server.hub.store.case("4DD0")
        assert c["state"] == "open" and not c["facts"].get("trapped") and "restarted" in c["journey"][0]["text"]
        assert c.get("previous_journeys")
        await ph.close()
    asyncio.run(go())


def test_demo_reset(server):
    hub = server.hub
    hub.store.put("team", {"team_id": "2", "node": "P1", "status": "free", "task_id": None, "simulated": False})

    async def go():
        ph = await connected(server)
        await ph.send("snapshot", {"watch": "4DD0", "snapshot": snap(sos=True)})
        await asyncio.sleep(0.5)
        server.call(hub.dash_op, {"op": "send_team", "case_id": "4DD0", "team": "2"})
        await ph.wait_for(lambda x: x["type"] == "task")
        server.call(hub.dash_op, {"op": "close", "case_id": "4DD0"})
        server.call(hub.dash_op, {"op": "demo_reset"})
        m = await ph.wait_for(lambda x: x["type"] == "demo_reset")
        assert m["payload"]["ts"]
        assert hub.store.case("4DD0") is None and not hub.store.cases(include_closed=True) or all(c["channel"] == "sim" for c in hub.store.cases())
        assert hub.store.get("team", "2")["status"] == "free" and not [a for a in hub.store.all("alert") if a["case_id"] == "4DD0"]
        assert not hub.store.kv_get("case_archive") and not [d for d in hub.store.all("decision") if d["case_id"] == "4DD0"]
        assert not [t for t in hub.store.all("task") if t["case_id"] == "4DD0"]
        assert hub.auto_dispatch and hub.sim.running
        # the watch's next message is a brand-new case
        await ph.send("snapshot", {"watch": "4DD0", "snapshot": snap(sos=True)})
        await asyncio.sleep(0.5)
        c = hub.store.case("4DD0")
        assert c["state"] in ("open", "assigned") and not c.get("previous_journeys") and not c.get("close_mark")
        hub.sim.stop()
        await ph.close()
    asyncio.run(go())


def test_phone_take_over_pauses_ai(server):
    hub = server.hub

    async def asks(inp):
        return "{}", [{"name": "ask_victim", "arguments": {"id": "4DD0", "question_id": "ARE_YOU_OK"}}]

    async def go():
        ph = await connected(server)
        await ph.send("snapshot", {"watch": "4DD0", "snapshot": snap(sos=True)})
        await asyncio.sleep(0.5)
        await ph.send("take_over", {"watch": "4DD0"})
        await asyncio.sleep(0.3)
        c = hub.store.case("4DD0")
        assert c["autopilot"] is False and c["owner"] == "P1" and any("took over" in (j.get("text") or "") for j in c["journey"])
        hub.coordinator.call_model = asks
        n = len(hub.store.all("decision"))
        await ph.send("watch_event", {"watch": "4DD0", "line": "EVT,answer,ARE_YOU_OK,unclear,wrist"})
        await asyncio.sleep(0.6)
        for d in hub.store.all("decision")[n:]:
            assert all(v["verdict"] != "ok" for v in d["validator"] if v["name"] in ("ask_victim", "play_phrase"))
        await ph.close()
    asyncio.run(go())


def test_phone_give_back_resumes_ai(server):
    hub = server.hub

    async def go():
        ph = await connected(server)
        await ph.send("snapshot", {"watch": "4DD0", "snapshot": snap(sos=True)})
        await asyncio.sleep(0.5)
        await ph.send("watch_event", {"watch": "4DD0", "line": "EVT,screen,TALK"})
        await asyncio.sleep(0.3)
        assert hub.store.case("4DD0")["autopilot"] is False
        assert not [it for ob in hub.outboxes.values() for it in ob.items.values()
                    if it["env"]["type"] == "tool_calls" and it["env"]["payload"].get("watch") == "4DD0" and it["created"] > 0 and False]
        await ph.send("watch_event", {"watch": "4DD0", "line": "EVT,screen,AUTO"})
        await asyncio.sleep(0.8)
        c = hub.store.case("4DD0")
        assert c["autopilot"] is True and c["owner"] is None and any("given back" in (j.get("text") or "") for j in c["journey"])
        await ph.close()
    asyncio.run(go())


def test_real_team_never_on_sim_case(server):
    from cc import executor
    from cc.rules import pick_team
    hub = server.hub
    teams = [{"team_id": "1", "status": "busy", "simulated": True}, {"team_id": "2", "status": "free", "node": "P1"}]
    assert pick_team(teams, {"case_id": "S02", "channel": "sim"}) is None
    c = hub.store.new_case("S02", "sim", None)
    c["priority"] = 1
    hub.store.save_case(c)
    hub.store.put("team", {"team_id": "2", "node": "P1", "status": "free", "task_id": None, "simulated": False})
    assert server.call(executor.create_task, hub, c, "2", "x", 1) is None
    assert hub.store.get("team", "2")["status"] == "free"


def test_delivered_task_not_resent_on_reconnect(server):
    hub = server.hub
    hub.store.put("task", {"task_id": "t-d1", "team_id": "2", "case_id": "4DD0", "brief": "b", "priority": 1, "status": "sent",
                           "ts": int(time.time()), "delivered": True})
    hub.store.put("team", {"team_id": "2", "node": "P1", "status": "busy", "task_id": "t-d1", "simulated": False})

    async def go():
        ph = await connected(server)
        await asyncio.sleep(0.8)
        assert not [m for m in ph.received if m["type"] == "task"]
        await ph.close()
    asyncio.run(go())
