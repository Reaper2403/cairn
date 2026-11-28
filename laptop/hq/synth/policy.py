"""A compact re-implementation of the frozen Coordinator policy (distil/coordinator job_description), used only to give the
SIMULATED posts realistic decision rows. `edge_calls` adds the kind of mistakes a small model makes, at a seeded rate."""
from __future__ import annotations

import random

Q_ORDER = ["MOVE_IF_HEAR", "BREATHING_OK", "ARE_YOU_TRAPPED", "ARE_YOU_HURT", "CAN_YOU_MOVE", "ANYONE_WITH_YOU"]
Q_FACT = {"ARE_YOU_TRAPPED": "trapped", "ARE_YOU_HURT": "injury", "ANYONE_WITH_YOU": "others_present"}


def _known(case: dict, qid: str) -> bool:
    for h in case.get("history") or []:
        if f"ask {qid} -> yes" in h or f"ask {qid} -> no" in h:
            return True
    f = case.get("facts") or {}
    if qid == "ARE_YOU_TRAPPED" and f.get("trapped") not in (None, "unknown"):
        return True
    if qid == "ARE_YOU_HURT" and f.get("injury"):
        return True
    if qid == "ANYONE_WITH_YOU" and (f.get("others_present") or 0) > 0:
        return True
    return False


def target_priority(inp: dict) -> tuple[int, str]:
    ev, c = inp["event"], inp["case"]
    w, f, d = c.get("watch") or {}, c.get("facts") or {}, ev.get("detail") or {}
    t = ev["type"]
    contacted = any("->" in h for h in c.get("history") or [])
    if t == "report":
        if d.get("urgency") == "high" or "no" in (d.get("conscious") or []):
            return 1, "urgent report"
        return (2, "urgent report") if d.get("urgency") == "med" else (3, "stable, answering")
    if (w.get("sos_active") or w.get("needs_attention")) and not contacted:
        return 1, "SOS, not yet contacted"
    tail = [h for h in (c.get("history") or []) if " ask " in h or " check " in h][-2:]
    if (len(tail) == 2 and all("no answer" in h or "no_response" in h for h in tail)) or c.get("missed_checkins", 0) >= 2 or (t == "check" and d.get("result") == "no_response" and c.get("missed_checkins", 0) >= 1):
        return 1, "not responding"
    if (w.get("hr_trend") == 1 and (w.get("hr_bpm") or 0) > 110) or t in ("fall", "impact"):
        return 1, "vitals worsening" if t not in ("fall", "impact") else "fall"
    inj = set(f.get("injury") or [])
    if f.get("conscious") == "no":
        return 1, "unconscious"
    if "breathing" in inj:
        return 1, "breathing problem"
    if "bleeding" in inj:
        return 1, "bleeding"
    if f.get("trapped") == "yes" and inj:
        return 1, "trapped and hurt"
    if f.get("trapped") == "yes":
        return 2, "trapped"
    if inj:
        return 2, "hurt"
    if w.get("body_state") == "still_long":
        return 2, "still_long"
    if f.get("distress") == "high":
        return 2, "distress"
    return 3, "stable, answering"


def reference_calls(inp: dict) -> list[dict]:
    ev, c, teams = inp["event"], inp["case"], inp.get("teams") or []
    cid, t, d = c["id"], inp["event"]["type"], inp["event"].get("detail") or {}
    w, f, hist = c.get("watch") or {}, c.get("facts") or {}, c.get("history") or []
    lang = w.get("lang") if w.get("lang") in ("en", "de", "ar") else "en"
    pr, reason = target_priority(inp)
    pr = min(pr, c.get("priority") or 3)
    calls: list[dict] = []
    fields = {}
    if t == "answer" and d.get("question_id") == "ARE_YOU_TRAPPED" and d.get("answer") in ("yes", "no"):
        fields["trapped"] = d["answer"]
    if t == "facts":
        fields = {k: v for k, v in d.items() if k in ("trapped", "injury", "others_present", "conscious", "distress", "lang", "needs_human") and f.get(k) != v}
    if pr < (c.get("priority") or 3) or fields:
        a = {"id": cid, "priority": pr, "reason": reason}
        if fields:
            a["fields"] = fields
        calls.append({"name": "update_case", "arguments": a})
    hr_reason = None
    if f.get("needs_human") or (t == "facts" and d.get("needs_human")):
        hr_reason = "child" if "child" in reason else "needs human"
    elif t == "answer" and d.get("answer") == "unclear":
        hr_reason = "unclear answer"
    elif reason in ("not responding", "vitals worsening", "fall", "SOS, not yet contacted", "unconscious", "urgent report") and pr == 1:
        hr_reason = reason
    if t == "approval" and d.get("status") == "declined":
        hr_reason = "brief declined"
    if hr_reason and not any(hr_reason in h for h in hist):
        calls.append({"name": "request_human", "arguments": {"id": cid, "reason": hr_reason}})
    quiet = c.get("quiet") or not c.get("autopilot", True)
    report = c.get("channel") == "report"
    asked = False
    if not quiet and not report and t != "approval":
        phrase = None
        answered_now = t == "answer" and d.get("answer") in ("yes", "no")
        if answered_now and d.get("question_id") == "ARE_YOU_TRAPPED" and d.get("answer") == "yes":
            phrase = "HELP_COMING"
        elif answered_now and w.get("sos_active") and not any("->" in h and "no answer" not in h for h in hist):
            phrase = "WE_HEARD_YOU"
        elif f.get("distress") == "high" or (t == "facts" and d.get("distress") == "high"):
            phrase = "HELP_COMING"
        nxt, lost = None, False
        if c.get("open_question") is None and c.get("questions_10min", 0) < 6:
            unclear = t == "answer" and d.get("answer") == "unclear"
            # MOVE_IF_HEAR only while contact is lost: no answer since the SOS, or a loss after the last answer
            last_ans = max([i for i, h in enumerate(hist) if ("-> yes" in h or "-> no" in h and "no answer" not in h or "check ok" in h)] or [-1])
            last_loss = max([i for i, h in enumerate(hist) if ("no answer" in h or "no_response" in h)] or [-1])
            lost = unclear or (t == "check" and d.get("result") == "no_response") or last_loss > last_ans or \
                (w.get("sos_active") and last_ans < 0 and not answered_now)
            if answered_now:
                lost = False
            for q in Q_ORDER:
                if q == "MOVE_IF_HEAR":
                    if lost:
                        nxt = q
                        break
                    continue
                if unclear and d.get("question_id") == q:
                    continue
                if not _known(c, q) and not (t == "answer" and d.get("question_id") == q):
                    nxt = q
                    break
        if nxt is None and phrase is None and pr >= 2 and f.get("distress") != "high" and not lost and not (t == "check" and d.get("result") == "no_response"):
            phrase = "SAVE_ENERGY"
        if phrase:
            calls.append({"name": "play_phrase", "arguments": {"id": cid, "phrase_id": phrase, "lang": lang}})
        if nxt:
            calls.append({"name": "ask_victim", "arguments": {"id": cid, "question_id": nxt}})
            asked = True
        if not asked:
            calls.append({"name": "set_checkin", "arguments": {"id": cid, "minutes": {1: 1, 2: 2}.get(pr, 5)}})
    elif not report and t == "approval":
        calls.append({"name": "set_checkin", "arguments": {"id": cid, "minutes": {1: 1, 2: 2}.get(pr, 5)}})
    briefed = any("brief" in h or "task" in h for h in hist)
    if pr == 1 and not briefed and t != "approval" and not quiet:
        free = [x for x in teams if x.get("status") == "free"]
        pick = next((x for x in free if x.get("near")), free[0] if free else None)
        if pick:
            calls.append({"name": "brief_team", "arguments": {"team": pick["id"], "priority": 1, "id": cid,
                                                              "text": brief_text(cid, c, d if report else None, reason)}})
    return calls


def brief_text(cid: str, c: dict, report: dict | None, reason: str) -> str:
    f = c.get("facts") or {}
    if report:
        s = f"Report {cid}: {report.get('people', 1)} people at {report.get('location_text', 'unknown')}"
        if report.get("hazards"):
            s += ", " + "/".join(report["hazards"])
        return (s + ". Check and extract.")[:160]
    bits = [f"Case {cid}: {reason}"]
    if f.get("trapped") == "yes":
        bits.append("trapped")
    if f.get("injury"):
        bits.append("injury " + "/".join(f["injury"]))
    if (f.get("others_present") or 0) > 0:
        bits.append(f"{f['others_present']} others with them")
    w = c.get("watch") or {}
    if w.get("still_min"):
        bits.append(f"still {w['still_min']} min")
    return (", ".join(bits) + ". Locate via beacon and extract.")[:160]


MUTATIONS = ["miss_request_human", "lower_priority", "repeat_question", "wrong_lang", "miss_brief", "extra_question"]


def edge_calls(inp: dict, rng: random.Random, err_rate: float) -> tuple[list[dict], str | None]:
    """The simulated 4B's output: usually the reference, sometimes a typical small-model slip."""
    ref = reference_calls(inp)
    if rng.random() >= err_rate:
        return ref, None
    m = rng.choice(MUTATIONS)
    calls = [dict(name=x["name"], arguments=dict(x["arguments"])) for x in ref]
    c = inp["case"]
    if m == "miss_request_human" and any(x["name"] == "request_human" for x in calls):
        calls = [x for x in calls if x["name"] != "request_human"]
    elif m == "lower_priority" and any(x["name"] == "update_case" and x["arguments"]["priority"] == 1 for x in calls):
        for x in calls:
            if x["name"] == "update_case":
                x["arguments"]["priority"] = 2
    elif m == "repeat_question" and any(x["name"] == "ask_victim" for x in calls) and c.get("history"):
        for h in reversed(c["history"]):
            if " ask " in h and "->" in h:
                q = h.split(" ask ")[1].split(" ")[0]
                for x in calls:
                    if x["name"] == "ask_victim":
                        x["arguments"]["question_id"] = q
                break
    elif m == "wrong_lang" and any(x["name"] == "play_phrase" for x in calls):
        for x in calls:
            if x["name"] == "play_phrase":
                x["arguments"]["lang"] = "de" if x["arguments"]["lang"] != "de" else "en"
    elif m == "miss_brief" and any(x["name"] == "brief_team" for x in calls):
        calls = [x for x in calls if x["name"] != "brief_team"]
    elif m == "extra_question" and c.get("open_question") and not any(x["name"] == "ask_victim" for x in calls) and c.get("channel") != "report":
        calls.append({"name": "ask_victim", "arguments": {"id": c["id"], "question_id": "ARE_YOU_OK"}})
    else:
        return ref, None
    return calls, m


def verdicts(inp: dict, calls: list[dict]) -> list[dict]:
    """COMMAND §9 verdicts + §8 autonomy, mirroring laptop/cc/validator.py for the cases the simulation produces."""
    c = inp["case"]
    w = c.get("watch") or {}
    lang = w.get("lang") if w.get("lang") in ("en", "de", "ar") else "en"
    out = []
    for x in calls:
        n, a = x["name"], x["arguments"]
        v = "ok"
        if n == "play_phrase" and a.get("lang") != lang:
            v = "rejected:lang"
        elif n == "ask_victim" and c.get("open_question"):
            v = "rejected:open_question"
        elif n in ("play_phrase", "ask_victim", "set_checkin") and c.get("channel") == "report":
            v = "rejected:report_channel"
        if n in ("brief_team", "merge_reports") or (n == "update_case" and a.get("priority", 3) > (c.get("priority") or 3)):
            au = "A2"
        elif n == "request_human" or (n == "update_case" and a.get("priority") == 1):
            au = "A1"
        else:
            au = "A0"
        out.append({"name": n, "verdict": v, "autonomy": au})
    return out
