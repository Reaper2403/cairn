"""HQ relay loop (COMMAND §14.7): poll hq_outbox → From HQ card → approve/decline → hq_requests in /api/hq_feed."""
import json
import urllib.request

import httpx

from cc import config

ITEMS = [
    {"id": "p-1", "type": "preposition", "args": {"resource": "rescue_team", "from_post": "cc-5", "to_post": "cc-2",
                                                  "to_post_name": "Bad Neuenahr", "reason": "3 P1 cases, no free team."},
     "rationale": "x", "approved_ts": 1},
    {"id": "p-2", "type": "risk_zone", "args": {"hazard": "flood", "level": "high", "outlook": "rising"}, "rationale": "DWD warning", "approved_ts": 2},
]


def fake_hq(seen):
    def handler(req: httpx.Request):
        seen.append(str(req.url))
        return httpx.Response(200, json={"post": "cc-5", "items": ITEMS})
    return httpx.AsyncClient(transport=httpx.MockTransport(handler))


def feed(server):
    return json.loads(urllib.request.urlopen(f"{server.http}/api/hq_feed").read())


def test_poll_creates_cards_once_and_asks_for_own_post(server):
    hub, seen = server.hub, []
    hub.hqlink.client = fake_hq(seen)
    assert server.call(hub.hqlink.poll_once) == 2
    assert server.call(hub.hqlink.poll_once) == 0  # same ids: no duplicate cards
    assert "post=cc-5" in seen[0] and config.SITE == "cc-5"
    reqs = hub.dash_state()["hq"]["requests"]
    assert [r["kind"] for r in reqs] == ["team", "info"]
    assert reqs[0]["text"].startswith("HQ request: send 1 rescue team to Bad Neuenahr.") and "life-threatening (P1)" in reqs[0]["text"]
    assert [x["status"] for x in feed(server)["hq_requests"]] == ["received", "received"]


def test_approve_briefs_team_and_done_flows_up(server):
    hub = server.hub
    hub.hqlink.client = fake_hq([])
    server.call(hub.hqlink.poll_once)
    hub.dash_op({"op": "hq_approve", "hq_id": "p-1", "team": "2"})  # team 2 is offline: refused
    assert hub.hqlink.get("p-1")["status"] == "pending"
    server.call(hub.dash_op, {"op": "hq_approve", "hq_id": "p-1", "team": "1"})
    r = hub.hqlink.get("p-1")
    assert r["status"] == "accepted" and r["team"] == "1"
    assert hub.store.get("team", "1")["status"] == "busy"
    task = next(t for t in hub.store.all("task") if t.get("hq_id") == "p-1")
    from cc import executor
    server.call(executor.task_ack, hub, task["task_id"], "done", "")
    f = feed(server)
    up = {x["hq_id"]: x for x in f["hq_requests"]}
    assert up["p-1"]["status"] == "done" and up["p-1"]["team"] == "1"
    assert f["kpis"]["teams_free"] == 1  # team 1 free again; team 2 offline is not free


def test_decline_with_reason(server):
    hub = server.hub
    hub.hqlink.client = fake_hq([])
    server.call(hub.hqlink.poll_once)
    server.call(hub.dash_op, {"op": "hq_decline", "hq_id": "p-1", "reason": "need it here"})
    up = {x["hq_id"]: x for x in feed(server)["hq_requests"]}
    assert up["p-1"] == {**up["p-1"], "status": "declined", "reason": "need it here"}
    assert hub.store.get("team", "1")["status"] == "free"


def test_poller_idle_while_uplink_off(server):
    assert server.hub.globalsvc.uplink is False
    assert server.hub.hqlink.last_poll_ts is None


def test_outbox_v2_shape_and_hq_case(server):
    hub = server.hub
    hub.store.new_case("4DD0", "watch", "P1")
    hub.hqlink.ingest([{"request_id": "r-9", "kind": "preposition", "title": "Send 1 team", "detail": "18 P1 at cc-4", "case_ids": [],
                        "resource": "team 1", "to_post": "cc-4", "approved_ts": 1, "approved_by": "HQ duty officer"}])
    r = hub.hqlink.get("r-9")
    assert r["kind"] == "team" and "Bad Neuenahr-Ahrweiler" in r["text"]
    from cc import executor
    c = hub.store.case("4DD0")
    executor.journey(c, "found", "rescuer phone P1", "watch heard")
    hub.store.save_case(c)
    d = json.loads(urllib.request.urlopen(f"{server.http}/api/hq_case/4DD0").read())
    assert d["hops"][0]["hop"] == "found" and d["label"] == "Case 4DD0 · Sinzig"


def test_replan_does_not_stack_brief_cards(server):
    """At most one pending brief_team per (case, team); re-plans update it; a task for the case expires the rest."""
    from cc import executor
    hub = server.hub
    c = hub.store.new_case("S01", "watch", "P1")
    c.update(priority=1, reason="SOS, not yet contacted")
    hub.store.save_case(c)
    for _ in range(3):
        server.call(hub.coordinator.run_once, "S01", {"type": "team_free", "detail": {"team": "1"}})
    pend = [a for a in hub.store.all("approval") if a["status"] == "pending" and a["case_id"] == "S01" and a["call"]["name"] == "brief_team"]
    assert len(pend) == 1
    hub.store.get("team", "2").update(status="free")
    server.call(executor.create_task, hub, hub.store.case("S01"), "2", "x", 1)
    assert not [a for a in hub.store.all("approval") if a["status"] == "pending" and a["case_id"] == "S01"]
