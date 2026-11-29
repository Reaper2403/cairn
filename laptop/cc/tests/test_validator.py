import time

from cc.validator import autonomy, validate

NOW = 1_000_000.0
TEAMS = [{"team_id": "2", "node": "P1", "status": "free"}, {"team_id": "1", "node": "SIM", "status": "busy", "simulated": True}]


def case(**kw):
    c = {"case_id": "4DD0", "channel": "watch", "node": "P1", "priority": 2, "autopilot": True, "owner": None,
         "watch": {"interaction": {"lang": "de"}}, "open_question": None, "q_times": [], "last_phrase_ts": 0, "quiet_until_ts": 0}
    c.update(kw)
    return c


def v(calls, c=None, ids=None):
    c = c or case()
    return [r["verdict"] for r in validate(calls, c, TEAMS, ids or {"4DD0", "R-1"}, now=NOW)]


def call(name, **a):
    return {"name": name, "arguments": a}


def test_ok_calls():
    assert v([call("play_phrase", id="4DD0", phrase_id="WE_HEARD_YOU", lang="de"), call("ask_victim", id="4DD0", question_id="ARE_YOU_HURT"),
              call("set_checkin", id="4DD0", minutes=5), call("request_human", id="4DD0", reason="x"),
              call("update_case", id="4DD0", priority=1)]) == ["ok"] * 5


def test_schema():
    assert v([call("nope", id="4DD0")]) == ["rejected:unknown_tool"]
    assert v([call("set_checkin", id="4DD0", minutes=31)])[0].startswith("rejected:schema")
    assert v([call("ask_victim", id="4DD0", question_id="WHERE_ARE_YOU")])[0].startswith("rejected:schema")
    assert v([call("request_human", id="4DD0", reason="x" * 91)])[0].startswith("rejected:schema")
    assert v([call("set_checkin", id="4DD0")])[0].startswith("rejected:schema")
    assert v([call("set_checkin", id="4DD0", minutes=2, extra=1)])[0].startswith("rejected:schema")
    assert v([call("update_case", id="4DD0", priority=1, fields={"trapped": "maybe"})])[0].startswith("rejected:schema")


def test_openai_shape_and_string_args():
    r = validate([{"type": "function", "function": {"name": "set_checkin", "arguments": '{"id":"4DD0","minutes":2}'}}], case(), TEAMS, {"4DD0"}, now=NOW)
    assert r[0]["verdict"] == "ok"


def test_grounding():
    assert v([call("set_checkin", id="7A1C", minutes=2)]) == ["rejected:wrong_id"]
    assert v([call("merge_reports", a="4DD0", b="ZZZZ")]) == ["rejected:unknown_case"]
    assert v([call("merge_reports", a="R-1", b="4DD0")]) == ["rejected:wrong_id"]
    assert v([call("merge_reports", a="4DD0", b="R-1")]) == ["ok"]
    assert v([call("brief_team", team="9", text="go", priority=1)]) == ["rejected:unknown_team"]
    assert v([call("brief_team", team="1", text="go", priority=1)]) == ["rejected:team_not_free"]  # team 1 is busy
    assert v([call("brief_team", team="2", text="go", priority=1, id="7A1C")]) == ["rejected:wrong_id"]
    assert v([call("play_phrase", id="4DD0", phrase_id="WE_HEARD_YOU", lang="en")]) == ["rejected:wrong_lang"]
    assert v([call("play_phrase", id="4DD0", phrase_id="WE_HEARD_YOU", lang="en")], case(watch=None)) == ["ok"]  # null lang → en
    rep = case(case_id="R-1", channel="report", watch=None)
    assert v([call("ask_victim", id="R-1", question_id="ARE_YOU_OK")], rep) == ["rejected:report_channel"]
    assert v([call("play_phrase", id="R-1", phrase_id="WE_HEARD_YOU", lang="en")], rep) == ["rejected:report_channel"]
    assert v([call("set_checkin", id="R-1", minutes=1)], rep) == ["rejected:report_channel"]


def test_rate_limits():
    assert v([call("play_phrase", id="4DD0", phrase_id="WE_HEARD_YOU", lang="de")], case(last_phrase_ts=NOW - 30)) == ["rejected:phrase_rate"]
    assert v([call("play_phrase", id="4DD0", phrase_id="WE_HEARD_YOU", lang="de"), call("play_phrase", id="4DD0", phrase_id="SAVE_ENERGY", lang="de")]) == ["ok", "rejected:phrase_rate"]
    assert v([call("ask_victim", id="4DD0", question_id="ARE_YOU_OK")], case(open_question={"qid": "X", "sent_ts": NOW - 10})) == ["rejected:question_open"]
    assert v([call("ask_victim", id="4DD0", question_id="ARE_YOU_OK")], case(open_question={"qid": "X", "sent_ts": NOW - 61})) == ["ok"]
    assert v([call("ask_victim", id="4DD0", question_id="ARE_YOU_OK"), call("ask_victim", id="4DD0", question_id="ARE_YOU_HURT")]) == ["ok", "rejected:question_open"]
    assert v([call("ask_victim", id="4DD0", question_id="ARE_YOU_OK")], case(q_times=[NOW - 500 + i for i in range(6)])) == ["rejected:question_rate"]


def test_quiet_window():
    c = case(quiet_until_ts=NOW + 30)
    assert v([call("play_phrase", id="4DD0", phrase_id="WE_HEARD_YOU", lang="de"), call("update_case", id="4DD0", priority=1),
              call("request_human", id="4DD0", reason="x"), call("brief_team", team="2", text="go", priority=1)], c) == \
        ["rejected:quiet", "ok", "ok", "rejected:quiet"]


def test_safety_eta_and_honest_brief():
    known = case(facts={"trapped": "yes", "injury": ["leg"], "people": 2})
    assert v([call("brief_team", team="2", text="4DD0 trapped 3 h, leg injury. Linden 4: 2 people. Bring cutting tools.", priority=1, id="4DD0")], known) == ["ok"]
    # the brief may not state a condition nobody reported (2B invented "trapped, breathing problem" before any answer)
    assert v([call("brief_team", team="2", text="4DD0: trapped, breathing problem, SOS active", priority=1, id="4DD0")]) == ["rejected:unsupported_fact"]
    assert v([call("brief_team", team="2", text="4DD0: SOS active, not yet contacted", priority=1, id="4DD0")]) == ["ok"]
    assert v([call("brief_team", team="2", text="4DD0 trapped", priority=1, id="4DD0")], case(answers={"ARE_YOU_TRAPPED": "yes"})) == ["ok"]
    assert v([call("brief_team", team="2", text="ETA 5 min, go to 4DD0", priority=1)]) == ["rejected:eta"]
    assert v([call("brief_team", team="2", text="team arriving in 5 minutes", priority=1)]) == ["rejected:eta"]
    released = case(autopilot=False, owner=None)
    for s in ("help in 5 min", "rescuers 10 minutes away", "Hilfe in 5 Minuten", "Sie sind gleich da", "team arriving"):
        assert v([call("resume_autopilot", id="4DD0", summary=s)], released) == ["rejected:eta"], s
    assert v([call("resume_autopilot", id="4DD0", summary="trapped, leg injury, answering")], released) == ["ok"]


def test_ownership():
    owned = case(autopilot=False, owner="operator")
    assert v([call("ask_victim", id="4DD0", question_id="ARE_YOU_OK")], owned) == ["rejected:autopilot_off"]
    assert v([call("play_phrase", id="4DD0", phrase_id="WE_HEARD_YOU", lang="de")], owned) == ["rejected:autopilot_off"]
    assert v([call("resume_autopilot", id="4DD0", summary="ok")], owned) == ["rejected:owner_set"]
    assert v([call("resume_autopilot", id="4DD0", summary="ok")], case()) == ["rejected:not_released"]
    assert v([call("update_case", id="4DD0", priority=1), call("request_human", id="4DD0", reason="x")], owned) == ["ok", "ok"]


def test_autonomy_levels():
    c = case(priority=2)
    assert autonomy(call("update_case", id="4DD0", priority=3), c) == "A2"  # lowering → approval
    assert autonomy(call("update_case", id="4DD0", priority=1), c) == "A1"  # change to P1
    assert autonomy(call("update_case", id="4DD0", priority=2), c) == "A0"
    assert autonomy(call("request_human", id="4DD0", reason="x"), c) == "A1"
    assert autonomy(call("brief_team", team="2", text="x", priority=1), c) == "A2"
    assert autonomy(call("merge_reports", a="4DD0", b="R-1"), c) == "A2"
    assert autonomy(call("play_phrase", id="4DD0", phrase_id="WE_HEARD_YOU", lang="de"), c) == "A0"
    # lowering passes the validator because it is routed to A2
    assert v([call("update_case", id="4DD0", priority=3)], c) == ["ok"]


def test_lang_falls_back_to_facts_then_en():
    pp = lambda lang: call("play_phrase", id="4DD0", phrase_id="WE_HEARD_YOU", lang=lang)
    c = case(watch=None, facts={"lang": "de"})
    assert v([pp("de")], c) == ["ok"] and v([pp("en")], c) == ["rejected:wrong_lang"]
    assert v([pp("de")], case(facts={"lang": "ar"})) == ["ok"]  # watch.lang wins
    assert v([pp("en")], case(watch=None, facts={"lang": "other"})) == ["ok"]


def test_help_coming_only_after_team_assigned():
    assert v([call("play_phrase", id="4DD0", phrase_id="HELP_COMING", lang="de")]) == ["rejected:no_team_assigned"]
    assert v([call("play_phrase", id="4DD0", phrase_id="HELP_COMING", lang="de")], case(has_task="t-1")) == ["ok"]


def test_team_fit_and_not_responding():
    teams = [{"team_id": "1", "status": "free", "simulated": True, "node": "SIM"}, {"team_id": "2", "status": "free", "node": "P1"}]
    br = lambda t, txt="4DD0: SOS active": call("brief_team", team=t, text=txt, priority=1, id="4DD0")
    assert [x["verdict"] for x in validate([br("1")], case(), teams, {"4DD0"})] == ["rejected:sim_team"]
    assert [x["verdict"] for x in validate([br("2")], case(), teams, {"4DD0"})] == ["ok"]
    assert [x["verdict"] for x in validate([br("2")], case(channel="sim"), teams, {"4DD0"})] == ["rejected:real_team_for_exercise"]
    answered = case(last_answer_ts=time.time() - 60)
    assert [x["verdict"] for x in validate([br("2", "4DD0 not responding, no answers")], answered, teams, {"4DD0"})] == ["rejected:unsupported_fact"]


def test_question_cooldown():
    now = time.time()
    c = case(q_last={"ARE_YOU_OK": now - 30})
    assert [x["verdict"] for x in validate([call("ask_victim", id="4DD0", question_id="ARE_YOU_OK")], c, TEAMS, {"4DD0"}, now)] == ["rejected:question_repeat"]
    c = case(q_times=[now - 200, now - 150, now - 100])
    assert [x["verdict"] for x in validate([call("ask_victim", id="4DD0", question_id="CAN_YOU_MOVE")], c, TEAMS, {"4DD0"}, now)] == ["rejected:question_rate"]
    c = case(q_times=[now - 200, now - 150, now - 100], state_change_ts=now - 90)
    assert [x["verdict"] for x in validate([call("ask_victim", id="4DD0", question_id="CAN_YOU_MOVE")], c, TEAMS, {"4DD0"}, now)] == ["ok"]


def test_reached_case_keeps_outcome():
    c = case(state="reached", priority=3)
    for cl in (call("update_case", id="4DD0", priority=1, reason="SOS, not yet contacted"), call("request_human", id="4DD0", reason="SOS")):
        assert [x["verdict"] for x in validate([cl], c, TEAMS, {"4DD0"})] == ["rejected:case_reached"]
