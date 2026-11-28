"""Offline tests: generator shapes/determinism, fusion validator, audit compare + Distil export format. No network."""
import json

from cairn_beacon import snapshot_missing_keys
from hq import audit, validator
from hq.synth import gen

ANCHOR = 1795860000


def test_generator_deterministic_and_shapes():
    a = gen.PostGen("cc-3", 7, ANCHOR).generate()
    b = gen.PostGen("cc-3", 7, ANCHOR).generate()
    assert [(r["event_id"], r["payload"]) for r in a] == [(r["event_id"], r["payload"]) for r in b]
    kinds = {r["kind"] for r in a}
    assert {"beacon", "snapshot", "watch_event", "decision", "approval", "task", "update", "sync"} <= kinds
    assert all(r["source"] == "sim" and r["site"] == "cc-3" for r in a)
    vers = [r["version"] for r in a]
    assert vers == sorted(vers) and len(set(vers)) == len(vers)
    tools = {t["function"]["name"] for t in audit.tools()}
    for r in a:
        p = json.loads(r["payload"])
        if r["kind"] == "snapshot":
            assert not snapshot_missing_keys(p["snapshot"]) and len(json.dumps(p["snapshot"])) < 1000
        if r["kind"] == "watch_event":
            assert p["line"].startswith("EVT,")
        if r["kind"] == "decision":
            assert set(p["input"]) == {"event", "case", "teams", "others"}
            assert all(c["name"] in tools for c in p["calls"]) and len(p["validator"]) == len(p["calls"])
            assert p["source"] in ("model", "rule") and p["model_version"]
    # offline windows: nothing syncs while the uplink is down
    for r in a:
        if r["synced_at"] is not None:
            assert any(lo <= r["synced_at"] < hi for lo, hi in gen.UPLINK["cc-3"])


CTX = {"posts": {"cc-1": {}, "cc-3": {}}, "stale": {"cc-1"}, "sources": {"s1"},
       "cases": {("cc-3", "4DD0"): {"open": True, "priority": 2}, ("cc-3", "7A1C"): {"open": True, "priority": 1}}}
POLY = [[50.53, 7.03], [50.54, 7.04], [50.535, 7.05]]


def test_validator_rules():
    ok = {"polygon": POLY, "hazard": "water", "level": "high", "outlook": "next_hour", "rationale": "Gauge rising, 11 P1 open", "sources": ["s1"], "confidence": 0.7}
    assert validator.validate("risk_zone", ok, CTX)[0] == "ok"
    assert validator.validate("risk_zone", dict(ok, sources=[]), CTX)[0].startswith("rejected:sources:required")
    assert validator.validate("risk_zone", dict(ok, polygon=[[50.53, 7.03], [50.54, 7.05], [50.53, 7.05], [50.54, 7.03]]), CTX)[0].startswith("rejected:polygon")
    assert validator.validate("risk_zone", dict(ok, polygon=[[51.0, 7.0], [51.1, 7.0], [51.0, 7.1]]), CTX)[0] == "rejected:polygon:outside_valley"
    # never lowers: 7A1C is already P1, so only 4DD0 is kept
    v, a = validator.validate("reprioritise", {"post": "cc-3", "case_ids": ["4DD0", "7A1C"], "to_priority": 1, "reason": "2 P2 inside water zone"}, CTX)
    assert v == "ok" and a["case_ids"] == ["4DD0"]
    assert validator.validate("reprioritise", {"post": "cc-3", "case_ids": ["7A1C"], "to_priority": 2, "reason": "x 1"}, CTX)[0].startswith("rejected:never_lowers")
    # stale post must be called stale
    pp = {"resource": "boat", "from_post": "cc-3", "to_post": "cc-1", "reason": "cc-1 has 13 P1 open", "expected_effect": "more P1 reached", "confidence": 0.6}
    assert validator.validate("preposition", pp, CTX)[0] == "rejected:cc-1_stale_not_stated"
    assert validator.validate("preposition", dict(pp, reason="cc-1 stale 96 min, 13 P1 open"), CTX)[0] == "ok"
    # no rescue-time promises
    assert validator.validate("situation_summary", {"text": "Victims at cc-3 will be rescued in 20 min"}, CTX)[0] == "rejected:promises_a_time"
    assert validator.validate("preposition", dict(pp, reason="cc-1 stale, 13 P1", expected_effect="ETA 15 min"), CTX)[0] == "rejected:promises_a_time"
    # citation required
    assert validator.validate("blind_spot", {"post": "cc-3", "reason": "looks quiet", "suggestion": "check"}, CTX)[0] == "rejected:no_citation"


def test_audit_compare_and_export_row():
    inp = {"event": {"type": "answer", "detail": {"question_id": "ARE_YOU_TRAPPED", "answer": "yes", "mode": "wrist"}},
           "case": {"id": "4DD0", "channel": "watch", "priority": 2, "autopilot": True, "watch": {"lang": "de"}, "facts": {}, "history": ["x" * 120],
                    "open_question": None}, "teams": [{"id": "A", "status": "free", "near": True}], "others": {}}
    edge = [{"name": "update_case", "arguments": {"id": "4DD0", "priority": 2, "reason": "trapped"}}, {"name": "play_phrase", "arguments": {"id": "4DD0", "phrase_id": "HELP_COMING", "lang": "en"}}]
    neon = [{"name": "update_case", "arguments": {"id": "4DD0", "priority": 1, "reason": "trapped and hurt"}}, {"name": "play_phrase", "arguments": {"id": "4DD0", "phrase_id": "HELP_COMING", "lang": "de"}}]
    agree, flags = audit.compare(inp, edge, neon)
    assert not agree and any("priority" in f for f in flags) and "safety: wrong lang" in flags
    row = audit.to_row(inp, neon)
    u = json.loads(row["messages"][0]["content"])
    assert u["case"]["history"] == []                    # scrubber dropped the 120-char string
    tc = row["messages"][1]["tool_calls"]
    assert tc[0]["function"]["name"] == "update_case" and isinstance(tc[0]["function"]["arguments"], dict)
    assert audit.safety_flags(u, [{"name": t["function"]["name"], "arguments": t["function"]["arguments"]} for t in tc]) == []


def test_move_must_state_cost_to_giving_post():
    ctx = dict(CTX, posts={"cc-5": {"p1_open": 3, "teams_free": 1}, "cc-4": {"p1_open": 11, "teams_free": 0}}, stale=set())
    mv = {"resource": "rescue_team", "from_post": "cc-5", "to_post": "cc-4", "reason": "cc-4 has 11 P1 and 0 free teams",
          "expected_effect": "more P1 reached at cc-4", "confidence": 0.7}
    assert validator.validate("preposition", mv, ctx)[0] == "rejected:cost_to_giving_post_not_stated"
    assert validator.validate("preposition", dict(mv, reason="cc-4 has 11 P1, 0 free teams; Sinzig keeps 0 free teams for its 3 P1"), ctx)[0] == "ok"


def test_findings_must_cite_and_because_must_exist():
    ctx = dict(CTX, findings={})
    assert validator.validate("finding", {"text": "Sinzig stretched: 4 P1, 1 free team", "based_on": ["posts_overview", "s1"]}, ctx)[0] == "ok"
    assert validator.validate("finding", {"text": "x", "based_on": ["made_up_tool"]}, ctx)[0] == "rejected:based_on:unknown"
    rz = {"polygon": POLY, "hazard": "water", "level": "high", "outlook": "now", "rationale": "11 P1", "sources": ["s1"], "confidence": 0.7, "because": ["f9"]}
    assert validator.validate("risk_zone", rz, ctx)[0] == "rejected:because:unknown_finding"
    assert validator.validate("risk_zone", dict(rz, because=["f1"]), dict(ctx, findings={"f1": {}}))[0] == "ok"
