from cc.rules import rule_calls

TEAMS = [{"team_id": "2", "node": "P1", "status": "free"}, {"team_id": "1", "node": "SIM", "status": "free", "simulated": True}]


def case(**kw):
    c = {"case_id": "4DD0", "channel": "watch", "node": "P1", "priority": 3, "autopilot": True, "owner": None, "facts": {},
         "watch": {"interaction": {"lang": "de", "sos_active": False}, "body_state": {"label": "ok"}, "vitals": {"hr_bpm": 80, "hr_trend": 0},
                   "motion": {"fall_recent": False, "still_s": 0}},
         "answers": {}, "open_question": None, "missed_checkins": 0, "unanswered_q": 0, "last_answer_ts": None, "sos_since_ts": None}
    c.update(kw)
    return c


def names(calls):
    return [c["name"] for c in calls]


def sos_case(**kw):
    c = case(sos_since_ts=100, **kw)
    c["watch"]["interaction"]["sos_active"] = True
    return c


def test_sos_not_contacted():
    calls = rule_calls({"type": "sos", "detail": {}}, sos_case(), TEAMS)
    assert names(calls) == ["update_case", "request_human", "ask_victim", "brief_team"]
    assert calls[0]["arguments"]["priority"] == 1 and calls[0]["arguments"]["reason"] == "SOS, not yet contacted"
    assert calls[2]["arguments"]["question_id"] == "MOVE_IF_HEAR"
    assert calls[3]["arguments"]["team"] == "2"  # near team (same node) preferred


def test_union_first_call_per_tool_most_urgent_priority():
    # trapped yes + vitals + not responding: union, one call per tool, P1, first reason in table order
    c = case(priority=2, last_answer_ts=200, missed_checkins=2)
    c["watch"]["vitals"] = {"hr_bpm": 120, "hr_trend": 1}
    calls = rule_calls({"type": "answer", "detail": {"question_id": "ARE_YOU_TRAPPED", "answer": "yes", "mode": "wrist"}}, c, TEAMS)
    assert names(calls) == ["update_case", "request_human", "play_phrase", "ask_victim", "set_checkin"]
    uc = calls[0]["arguments"]
    assert uc["priority"] == 1 and uc["reason"] == "not responding" and uc["fields"] == {"trapped": "yes"}
    assert calls[1]["arguments"]["reason"] == "not responding"
    assert calls[3]["arguments"]["question_id"] == "ARE_YOU_HURT"  # the trapped row's ask comes before 'next unknown'
    assert calls[4]["arguments"]["minutes"] == 1


def test_next_unknown_question_order():
    c = case(last_answer_ts=200, answers={"MOVE_IF_HEAR": "yes", "BREATHING_OK": "yes"})
    calls = rule_calls({"type": "answer", "detail": {"question_id": "BREATHING_OK", "answer": "yes", "mode": "touch"}}, c, TEAMS)
    assert calls[-1] == {"name": "ask_victim", "arguments": {"id": "4DD0", "question_id": "ARE_YOU_TRAPPED"}}


def test_calm_and_answered():
    ans = {q: "no" for q in ["BREATHING_OK", "ARE_YOU_TRAPPED", "ARE_YOU_HURT", "CAN_YOU_MOVE", "ANYONE_WITH_YOU"]}
    ans["BREATHING_OK"] = "yes"
    c = case(last_answer_ts=200, answers=ans)
    calls = rule_calls({"type": "answer", "detail": {"question_id": "ANYONE_WITH_YOU", "answer": "no", "mode": "touch"}}, c, TEAMS)
    assert names(calls) == ["play_phrase", "set_checkin"]
    assert calls[0]["arguments"] == {"id": "4DD0", "phrase_id": "SAVE_ENERGY", "lang": "de"}


def test_never_lowers_priority():
    c = case(priority=1, reason="SOS", last_answer_ts=200, answers={q: "no" for q in ["BREATHING_OK", "ARE_YOU_TRAPPED", "ARE_YOU_HURT", "CAN_YOU_MOVE", "ANYONE_WITH_YOU"]})
    calls = rule_calls({"type": "answer", "detail": {"question_id": "ANYONE_WITH_YOU", "answer": "no", "mode": "touch"}}, c, TEAMS)
    assert all(x["arguments"].get("priority", 1) <= 1 for x in calls if x["name"] == "update_case")


def test_report_case_no_victim_tools():
    c = case(case_id="R-1", channel="report", watch=None, node="P1")
    calls = rule_calls({"type": "report", "detail": {"urgency": "high", "conscious": ["no"]}}, c, TEAMS)
    assert names(calls) == ["update_case", "request_human"]


def test_owned_case_only_update_and_human():
    c = sos_case(autopilot=False, owner="operator")
    assert set(names(rule_calls({"type": "sos", "detail": {}}, c, TEAMS))) <= {"update_case", "request_human", "brief_team"}  # team proposals still allowed (need OK)


def test_released_resumes():
    c = case(autopilot=False, owner=None, reason="trapped")
    assert names(rule_calls({"type": "released", "detail": {}}, c, TEAMS)) == ["resume_autopilot"]



def test_breathing_no_is_p1():
    calls = rule_calls({"type": "answer", "detail": {"question_id": "BREATHING_OK", "answer": "no"}}, case(), TEAMS)
    up = next(c for c in calls if c["name"] == "update_case")
    assert up["arguments"]["priority"] == 1 and up["arguments"]["reason"] == "not breathing normally"


def test_trapped_before_team_says_we_heard_you():
    calls = rule_calls({"type": "answer", "detail": {"question_id": "ARE_YOU_TRAPPED", "answer": "yes"}}, case(), TEAMS)
    assert next(c for c in calls if c["name"] == "play_phrase")["arguments"]["phrase_id"] == "WE_HEARD_YOU"
