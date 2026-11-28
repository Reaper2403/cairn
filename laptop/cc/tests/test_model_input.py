import json
from pathlib import Path

from cc.coordinator import build_input, parse_model_output

FX = Path(__file__).parent / "fixtures"
NOW = 1_795_867_200.0


def test_model_input_matches_distil_golden():
    """Same shape as the Distil Coordinator dataset row (distil/coordinator/train.jsonl #1)."""
    gold = json.loads((FX / "model_input_answer.json").read_text())
    snap = json.loads((FX.parents[2] / "fixtures" / "snapshot_v1.json").read_text())
    snap["device"]["battery_pct"] = 71
    case = {"case_id": "4DD0", "channel": "watch", "node": "P1", "priority": 2, "needs_human": False, "autopilot": True, "owner": None,
            "state": "open", "watch": snap, "beacon": None,
            "facts": {"trapped": "yes", "injury": ["leg"], "others_present": 1, "conscious": "yes", "distress": "high", "lang": "de", "needs_human": False},
            "history": ["14:02 ask ARE_YOU_HURT -> yes (wrist)", "14:03 play HELP_COMING"], "open_question": None,
            "q_times": [NOW - 120, NOW - 60], "missed_checkins": 0, "last_answer_ts": NOW - 60, "quiet_until_ts": 0, "created_ts": NOW - 900}
    teams = [{"team_id": "2", "node": "P1", "status": "free"}, {"team_id": "1", "node": "SIM", "status": "busy", "simulated": True}]
    others = [case] + [{"case_id": f"X{i}", "priority": 1 if i == 0 else 3, "state": "open"} for i in range(6)]
    got = build_input(gold["event"], case, teams, others, now=NOW)
    assert got == gold


def test_parse_model_output_variants():
    assert parse_model_output({"content": "NO_ACTION"}) == []
    assert parse_model_output({"tool_calls": [{"id": "c1", "type": "function", "function": {"name": "set_checkin", "arguments": "{\"id\":\"4DD0\",\"minutes\":5}"}}]}) == \
        [{"name": "set_checkin", "arguments": {"id": "4DD0", "minutes": 5}}]
    txt = '<tool_call>\n{"name": "ask_victim", "arguments": {"id": "4DD0", "question_id": "ARE_YOU_OK"}}\n</tool_call>\n<tool_call>{"name":"set_checkin","arguments":{"id":"4DD0","minutes":1}}</tool_call>'
    assert [c["name"] for c in parse_model_output({"content": txt})] == ["ask_victim", "set_checkin"]
