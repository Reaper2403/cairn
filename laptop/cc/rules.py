"""Rule-based fallback coordinator (COMMAND §10), extending PHONE §7.3 rule-v1. Same tool-call output as the model."""
from __future__ import annotations

QUESTION_ORDER = ["BREATHING_OK", "ARE_YOU_TRAPPED", "ARE_YOU_HURT", "CAN_YOU_MOVE", "ANYONE_WITH_YOU"]
RESPONSIVE_Q = ("MOVE_IF_HEAR", "ARE_YOU_OK")
MODES = ["DORMANT", "RESCUE", "LINKED"]
BODY = ["ok", "moving", "still_long", "fall", "impact", "shaking", "sos"]
FLAG_BITS = ["vad", "sos_active", "fall_recent", "answered_recent", "low_battery", "hr_external", "needs_attention"]


def _flags(b: dict) -> dict:
    f = b.get("flags")
    if isinstance(f, dict):
        return f
    raw = b.get("flags_raw", f if isinstance(f, int) else 0) or 0
    return {n: bool(raw >> i & 1) for i, n in enumerate(FLAG_BITS)}


def watch_state(case: dict) -> dict:
    """Normalised watch fields from the latest snapshot (preferred) and beacon. Lenient: every field may be None."""
    s, b = case.get("watch") or {}, case.get("beacon") or {}
    fl = _flags(b) if b else {}
    g = lambda d, *ks: _dig(d, ks)
    mode = g(s, "mode") or b.get("mode")
    if isinstance(mode, int):
        mode = MODES[mode] if mode < 3 else None
    body = g(s, "body_state", "label") if isinstance(s.get("body_state"), dict) else s.get("body_state")
    body = body or b.get("body_state")
    if isinstance(body, int):
        body = BODY[body] if body < len(BODY) else None
    still_s = g(s, "motion", "still_s")
    sos = g(s, "interaction", "sos_active")
    if sos is None and b:
        sos = fl.get("sos_active")
    fall = g(s, "motion", "fall_recent")
    if fall is None and b:
        fall = fl.get("fall_recent")
    band = g(s, "proximity", "band") or b.get("band") or "unknown"
    batt = g(s, "device", "battery_pct")
    if batt is None:
        batt = b.get("battery_pct")
    hr = g(s, "vitals", "hr_bpm") if s else None
    if hr is None:
        hr = b.get("hr_bpm") or None
    trend = g(s, "vitals", "hr_trend") if s else None
    if trend is None:
        trend = b.get("hr_trend")
    return {"mode": mode, "body_state": body, "hr_bpm": hr, "hr_trend": trend,
            "still_min": (still_s // 60 if isinstance(still_s, (int, float)) else b.get("still_min")),
            "sos_active": bool(sos), "needs_attention": bool(fl.get("needs_attention")), "fall_recent": bool(fall),
            "proximity": band, "battery": batt, "lang": g(s, "interaction", "lang")}


def victim_lang(case: dict) -> str:
    """Phrase language: watch.lang, else facts.lang, else en (COMMAND §9 grounding, clarified with the reviewer)."""
    for l in (watch_state(case)["lang"], (case.get("facts") or {}).get("lang")):
        if l in ("en", "de", "ar"):
            return l
    return "en"


def _dig(d, ks):
    for k in ks:
        if not isinstance(d, dict):
            return None
        d = d.get(k)
    return d


def known_questions(case: dict) -> set[str]:
    k = {q for q, a in (case.get("answers") or {}).items() if a in ("yes", "no")}
    f = case.get("facts") or {}
    if f.get("trapped") in ("yes", "no"):
        k.add("ARE_YOU_TRAPPED")
    if f.get("injury"):
        k.add("ARE_YOU_HURT")
    if (f.get("others_present") or 0) > 0:
        k.add("ANYONE_WITH_YOU")
    return k


def contacted(case: dict) -> bool:
    """An answer since the SOS began (or ever, if no SOS)."""
    la, ss = case.get("last_answer_ts"), case.get("sos_since_ts")
    return la is not None and (ss is None or la >= ss)


def next_question(case: dict) -> str | None:
    if not contacted(case):
        return "MOVE_IF_HEAR"
    known = known_questions(case)
    for q in QUESTION_ORDER:
        if q not in known:
            return q
    return None


def local_priority(case: dict, w: dict) -> int:
    """PHONE §7.3 local priority."""
    if w["sos_active"] or w["needs_attention"] or w["fall_recent"] or (case.get("missed_checkins") or 0) >= 2:
        return 1
    if w["body_state"] == "still_long" or (case.get("unanswered_q") or 0) > 0 or (case.get("open_question") and not contacted(case)):
        return 2
    return 3


def pick_team(teams: list[dict], case: dict) -> dict | None:
    free = [t for t in teams if t.get("status") == "free"]
    sim = case.get("channel") == "sim"
    if sim:
        free = [t for t in free if t.get("simulated")]  # exercise victims get simulated teams only, never a real rescuer
    else:
        free = [t for t in free if not t.get("simulated")] or free  # real victim → real team first
    near = [t for t in free if case.get("node") and t.get("node") == case.get("node")]
    return (near or free or [None])[0]


def brief_text(case: dict, w: dict, reason: str) -> str:
    f = case.get("facts") or {}
    bits = [f"{case['case_id']}: {reason}"]
    if f.get("trapped") == "yes":
        bits.append("trapped")
    if f.get("injury"):
        bits.append("injury " + "/".join(f["injury"]))
    if (f.get("others_present") or 0) > 0:
        bits.append(f"{f['others_present']} other(s) with them")
    if w.get("hr_bpm"):
        bits.append(f"HR {w['hr_bpm']}")
    if f.get("location_text"):
        bits.append(str(f["location_text"]))
    bits.append("Locate and assess.")
    return ", ".join(bits)[:160]


def rule_calls(event: dict, case: dict, teams: list[dict]) -> list[dict]:
    """Union of matching rows in table order; first call per tool; most urgent priority wins."""
    cid, et, det = case["case_id"], event.get("type"), event.get("detail") or {}
    w = watch_state(case)
    lang = victim_lang(case)
    victim = case.get("channel") != "report"
    rows: list[list[tuple]] = []
    f = case.get("facts") or {}

    # 1. SOS / needs_attention, not contacted
    if (w["sos_active"] or w["needs_attention"]) and not contacted(case):
        r = [("update_case", {"id": cid, "priority": 1, "reason": "SOS, not yet contacted"}),
             ("request_human", {"id": cid, "reason": "SOS, not yet contacted"})]
        t = pick_team(teams, case)
        if t and not case.get("has_task"):
            r.append(("brief_team", {"team": str(t["team_id"]), "text": brief_text(case, w, "SOS, not yet contacted"), "priority": 1, "id": cid}))
        rows.append(r)
    # 2. not responding
    if (case.get("missed_checkins") or 0) >= 2 or (case.get("unanswered_q") or 0) >= 2 or (et == "check" and det.get("result") == "no_response"):
        rows.append([("update_case", {"id": cid, "priority": 1, "reason": "not responding"}),
                     ("request_human", {"id": cid, "reason": "not responding"}),
                     ("set_checkin", {"id": cid, "minutes": 1})])
    # 3. trapped yes
    if et == "answer" and det.get("question_id") == "ARE_YOU_TRAPPED" and det.get("answer") == "yes":
        rows.append([("update_case", {"id": cid, "priority": 1, "reason": "trapped", "fields": {"trapped": "yes"}}),
                     ("play_phrase", {"id": cid, "phrase_id": "HELP_COMING" if case.get("has_task") else "WE_HEARD_YOU", "lang": lang}),
                     ("ask_victim", {"id": cid, "question_id": "ARE_YOU_HURT"})])
    # 3a. breathing not normal → P1 at once
    if (et == "answer" and det.get("question_id") == "BREATHING_OK" and det.get("answer") == "no") or (case.get("answers") or {}).get("BREATHING_OK") == "no":
        rows.append([("update_case", {"id": cid, "priority": 1, "reason": "not breathing normally"}),
                     ("request_human", {"id": cid, "reason": "not breathing normally"})])
    # 3b. unclear answer → human (MODELS.md validator rule: ambiguous speech)
    if et == "answer" and det.get("answer") == "unclear":
        rows.append([("request_human", {"id": cid, "reason": "unclear answer"})])
    # 4. next unknown question
    nq = next_question(case)
    if et == "checkin_due" and nq is None:
        nq = "ARE_YOU_OK"
    if victim and nq and not case.get("open_question"):
        rows.append([("ask_victim", {"id": cid, "question_id": nq})])
    # 5. vitals
    if (w["hr_trend"] == 1 and (w["hr_bpm"] or 0) > 110) or w["fall_recent"] or et in ("fall", "impact"):
        rows.append([("update_case", {"id": cid, "priority": 1, "reason": "vitals"}), ("request_human", {"id": cid, "reason": "vitals"})])
    # 6. facts needs_human
    if f.get("needs_human") or (et in ("facts", "report") and det.get("needs_human")):
        rows.append([("request_human", {"id": cid, "reason": "needs human (facts)"})])
    # 6b. reports (extension for channel:report): urgency high
    if et == "report" and (det.get("urgency") == "high" or "no" in (det.get("conscious") or [])):
        rows.append([("update_case", {"id": cid, "priority": 1, "reason": "urgent report"}), ("request_human", {"id": cid, "reason": "urgent report"})])
    # 6c. tool failed no_link
    if et == "tool_failed" and det.get("detail") == "no_link":
        rows.append([("request_human", {"id": cid, "reason": "watch unreachable"}), ("set_checkin", {"id": cid, "minutes": 1})])
    # 6d. brief declined
    if et == "approval" and det.get("tool") == "brief_team" and det.get("status") == "declined":
        rows.append([("request_human", {"id": cid, "reason": "brief declined"})])
    # 6e. team free -> brief a P1 case without a team
    if et in ("team_free", "unattended_p1") and case.get("priority") == 1 and not case.get("has_task"):
        t = next((t for t in teams if str(t["team_id"]) == str(det.get("team")) and t.get("status") == "free"), None) or pick_team(teams, case)
        if t:
            rows.append([("brief_team", {"team": str(t["team_id"]), "text": brief_text(case, w, case.get("reason") or "P1"), "priority": 1, "id": cid})])
    # 7. calm and answered
    if victim and contacted(case) and next_question(case) is None and not w["sos_active"] and et == "answer":
        rows.append([("play_phrase", {"id": cid, "phrase_id": "SAVE_ENERGY", "lang": lang}), ("set_checkin", {"id": cid, "minutes": 5})])
    # released → resume autopilot
    if et == "released" and not case.get("owner") and not case.get("autopilot", True):
        rows.insert(0, [("resume_autopilot", {"id": cid, "summary": (case.get("reason") or "case state unchanged")[:120]})])

    calls: dict[str, dict] = {}
    for row in rows:
        for name, args in row:
            if name not in calls:
                calls[name] = dict(args)
            elif name == "update_case" and args["priority"] < calls[name]["priority"]:
                fields = calls[name].get("fields")
                calls[name] = dict(args)
                if fields:
                    calls[name]["fields"] = {**fields, **args.get("fields", {})}
            elif name == "update_case" and args.get("fields"):
                calls[name]["fields"] = {**calls[name].get("fields", {}), **args["fields"]}
    # SOS answered: keep the priority but stop saying "not yet contacted"
    if contacted(case) and case.get("reason") == "SOS, not yet contacted" and "update_case" not in calls:
        calls["update_case"] = {"id": cid, "priority": case.get("priority") or 1, "reason": "SOS, answering"}
    # priority when the rules are silent (PHONE §7.3); never lower
    lp = local_priority(case, w)
    if "update_case" not in calls and lp < (case.get("priority") or 3):
        calls["update_case"] = {"id": cid, "priority": lp, "reason": "SOS" if lp == 1 else "still / unanswered"}
    if "update_case" in calls:
        cur = case.get("priority") or 3
        calls["update_case"]["priority"] = min(calls["update_case"]["priority"], cur)
        if calls["update_case"]["priority"] == cur and not calls["update_case"].get("fields") and case.get("reason") == calls["update_case"].get("reason"):
            del calls["update_case"]
    order = ["resume_autopilot", "update_case", "request_human", "play_phrase", "ask_victim", "set_checkin", "brief_team", "merge_reports"]
    if not case.get("autopilot", True) and "resume_autopilot" not in calls:
        order = ["update_case", "request_human", "brief_team"]  # a team proposal still needs the operator's OK
    if "resume_autopilot" in calls:
        order = ["resume_autopilot"]
    # don't re-request a human for the same reason
    if "request_human" in calls and case.get("needs_human") and calls["request_human"]["reason"] == case.get("human_reason"):
        del calls["request_human"]
    return [{"name": n, "arguments": calls[n]} for n in order if n in calls]
