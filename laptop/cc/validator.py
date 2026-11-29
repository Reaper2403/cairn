"""Validator (COMMAND §9) + autonomy classification (§8). Pure functions; state comes in as dicts."""
from __future__ import annotations

import json
import re
import time
from functools import lru_cache

from . import config
from .rules import victim_lang

VICTIM_TOOLS = {"play_phrase", "ask_victim", "set_checkin"}
QUIET_OK = {"update_case", "request_human"}
VICTIM_ETA = [re.compile(p, re.I) for p in (r"\bin \d+\s*(min|mins|minute|minutes)\b", r"\b\d+\s*(min|mins|minute|minutes) away\b",
                                             r"\bin \d+\s*minuten\b", r"\bgleich da\b", r"\barriving\b", r"\beta\b")]
BRIEF_ETA = [re.compile(p, re.I) for p in (r"\beta\b", r"\barriving\b", r"\barrive in\b", r"\bwill be there in\b",
                                            r"\b\d+\s*(min|mins|minutes) away\b")]


@lru_cache(maxsize=1)
def tools_schema() -> dict:
    return {t["function"]["name"]: t["function"]["parameters"] for t in json.loads(config.TOOLS_PATH.read_text())}


def _check(schema: dict, v, path: str) -> str | None:
    t = schema.get("type")
    if t == "object":
        if not isinstance(v, dict):
            return f"{path}:not_object"
        props = schema.get("properties", {})
        for r in schema.get("required", []):
            if r not in v:
                return f"{path}.{r}:missing"
        for k, x in v.items():
            if k not in props:
                if schema.get("additionalProperties") is False:
                    return f"{path}.{k}:unknown"
                continue
            e = _check(props[k], x, f"{path}.{k}")
            if e:
                return e
        return None
    if t == "string":
        if not isinstance(v, str):
            return f"{path}:not_string"
        if "maxLength" in schema and len(v) > schema["maxLength"]:
            return f"{path}:too_long"
    elif t == "integer":
        if isinstance(v, bool) or not isinstance(v, int):
            return f"{path}:not_integer"
        if "minimum" in schema and v < schema["minimum"] or "maximum" in schema and v > schema["maximum"]:
            return f"{path}:out_of_range"
    elif t == "boolean":
        if not isinstance(v, bool):
            return f"{path}:not_boolean"
    elif t == "array":
        if not isinstance(v, list):
            return f"{path}:not_array"
        for i, x in enumerate(v):
            e = _check(schema.get("items", {}), x, f"{path}[{i}]")
            if e:
                return e
    if "enum" in schema and v not in schema["enum"]:
        return f"{path}:bad_enum"
    return None


def normalize_call(call: dict) -> dict:
    """Accept {name, arguments} or OpenAI {function:{name, arguments}}; arguments may be a JSON string."""
    if "function" in call:
        call = call["function"]
    args = call.get("arguments", {})
    if isinstance(args, str):
        try:
            args = json.loads(args) if args.strip() else {}
        except json.JSONDecodeError:
            args = {"__unparsable__": args}
    # small models often emit integers as strings
    return {"name": call.get("name"), "arguments": args if isinstance(args, dict) else {"__unparsable__": args}}


def autonomy(call: dict, case: dict) -> str:
    n, a = call["name"], call["arguments"]
    if n in ("brief_team", "merge_reports"):
        return "A2"
    if n == "update_case":
        p, cur = a.get("priority"), case.get("priority") or 3
        if isinstance(p, int) and p > cur:
            return "A2"
        if p == 1 and cur != 1:
            return "A1"
        return "A0"
    if n == "request_human":
        return "A1"
    return "A0"


def validate(calls: list[dict], case: dict, teams: list[dict], case_ids: set[str], now: float | None = None) -> list[dict]:
    """Returns [{"call", "verdict", "autonomy"}] in input order. Rate limits account for earlier ok calls in the same batch."""
    now = time.time() if now is None else now
    schemas = tools_schema()
    cid = case["case_id"]
    team_ids = {str(t["team_id"]) for t in teams}
    free_ids = {str(t["team_id"]) for t in teams if t.get("status") in (None, "free")}
    lang = victim_lang(case)
    last_phrase = case.get("last_phrase_ts") or 0
    oq = case.get("open_question")
    q_recent = [t for t in (case.get("q_times") or []) if now - t < 600]
    quiet = now < (case.get("quiet_until_ts") or 0)
    out = []
    for raw in calls:
        call = normalize_call(raw)
        n, a = call["name"], call["arguments"]
        verdict = "ok"
        if n not in schemas:
            verdict = "rejected:unknown_tool"
        else:
            err = _check(schemas[n], a, "args")
            if err:
                verdict = f"rejected:schema:{err}"
        if verdict == "ok":
            verdict = _rules(n, a, case, cid, team_ids, free_ids, case_ids, lang, last_phrase, oq, q_recent, quiet, now)
        if verdict == "ok" and n == "brief_team":
            verdict = team_fit(str(a["team"]), case, teams)
        if verdict == "ok":
            if n == "play_phrase":
                last_phrase = now
            elif n == "ask_victim":
                oq = {"qid": a["question_id"], "sent_ts": now}
                q_recent.append(now)
        out.append({"call": call, "verdict": verdict, "autonomy": autonomy(call, case) if n in schemas else None})
    return out


def _rules(n, a, case, cid, team_ids, free_ids, case_ids, lang, last_phrase, oq, q_recent, quiet, now) -> str:
    # 2. grounding
    if n == "merge_reports":
        if a["a"] != cid:
            return "rejected:wrong_id"
        if a["b"] not in case_ids or a["b"] == cid:
            return "rejected:unknown_case"
    elif n == "brief_team":
        if "id" in a and a["id"] != cid:
            return "rejected:wrong_id"
    elif a.get("id") != cid:
        return "rejected:wrong_id"
    if n == "brief_team" and str(a["team"]) not in team_ids:
        return "rejected:unknown_team"
    if n == "brief_team" and str(a["team"]) not in free_ids:
        return "rejected:team_not_free"  # never propose a busy or offline team
    if n == "play_phrase" and a.get("phrase_id") in ("HELP_COMING", "RESCUERS_CLOSE", "RESCUERS_MINUTES") and not case.get("has_task"):
        return "rejected:no_team_assigned"  # never promise help before a team is assigned
    if n == "play_phrase" and a["lang"] != lang:
        return "rejected:wrong_lang"
    if n in VICTIM_TOOLS and case.get("channel") == "report":
        return "rejected:report_channel"
    # a reached or closed case keeps its outcome: no re-triage, operator alert or team brief from a late decision
    if case.get("state") in ("reached", "closed") and n in ("update_case", "request_human", "brief_team"):
        return "rejected:case_reached"
    # 6. ownership (before quiet so the reason is the stronger one)
    if not case.get("autopilot", True) and n in VICTIM_TOOLS:
        return "rejected:autopilot_off"
    if n == "resume_autopilot":
        if case.get("owner"):
            return "rejected:owner_set"
        if case.get("autopilot", True):
            return "rejected:not_released"
    # 4. quiet window
    if quiet and n not in QUIET_OK:
        return "rejected:quiet"
    # 3. rate limits
    if n == "play_phrase" and now - last_phrase < config.PHRASE_MIN_GAP_S:
        return "rejected:phrase_rate"
    if n == "ask_victim":
        if oq and now - (oq.get("sent_ts") or 0) < config.QUESTION_TTL_S:
            return "rejected:question_open"
        if len(q_recent) >= config.MAX_Q_PER_10MIN:
            return "rejected:question_rate"
        if now - ((case.get("q_last") or {}).get(a.get("question_id")) or 0) < 60:
            return "rejected:question_repeat"  # same question again within 60 s (it kept asking "are you ok?")
        since = case.get("state_change_ts") or 0
        if len([t for t in q_recent if now - t < 300 and t > since]) >= 3:
            return "rejected:question_rate"  # max 3 questions per 5 min unless the watch state changed
    # 5. safety
    if n == "resume_autopilot" and any(p.search(a["summary"]) for p in VICTIM_ETA):
        return "rejected:eta"
    if n == "brief_team" and any(p.search(a["text"]) for p in BRIEF_ETA):
        return "rejected:eta"
    if n == "brief_team" and unsupported_fact(a["text"], case):
        return "rejected:unsupported_fact"  # the brief may only state what the victim or a rescuer reported
    return "ok"


# brief_team grounding: a fact word in the brief needs a known value in case.facts or the victim's answers (any value,
# so "not trapped" is fine once known). Keeps the model from inventing a condition the team then acts on.
BRIEF_FACTS = [
    (re.compile(r"\btrapped\b|\bstuck\b", re.I), ("trapped",), "ARE_YOU_TRAPPED"),
    (re.compile(r"\bbreath", re.I), (), "BREATHING_OK"),
    (re.compile(r"\balone\b|\bothers?\b|\bpeople with\b", re.I), ("others_present", "people"), "ANYONE_WITH_YOU"),
    (re.compile(r"\bunconscious\b|\bconscious\b", re.I), ("conscious",), None),
    (re.compile(r"\binjur|\bhurt\b|\bbleed", re.I), ("injury",), "ARE_YOU_HURT"),
]


def team_fit(team_id: str, case: dict, teams: list[dict]) -> str:
    """A real victim gets a real team when one is free; an exercise (sim) case gets a simulated team when one is free."""
    t = next((x for x in teams if str(x["team_id"]) == team_id), None)
    if not t:
        return "ok"
    free = [x for x in teams if x.get("status") in (None, "free")]
    if case.get("channel") != "sim" and t.get("simulated") and any(not x.get("simulated") for x in free):
        return "rejected:sim_team"
    if case.get("channel") == "sim" and not t.get("simulated"):
        return "rejected:real_team_for_exercise"  # a real rescuer is NEVER tasked to a simulated victim
    return "ok"


NOT_RESPONDING = re.compile(r"not respond|unresponsive|no answers?\b|not answering|missed (\d+ )?check|no response", re.I)


def unsupported_fact(text: str, case: dict, now: float | None = None) -> bool:
    f, ans = case.get("facts") or {}, case.get("answers") or {}
    now = time.time() if now is None else now
    if NOT_RESPONDING.search(text or "") and case.get("last_answer_ts") and now - case["last_answer_ts"] < 600:
        return True  # the victim answered in the last 10 min: "not responding" contradicts the case
    for rx, keys, qid in BRIEF_FACTS:
        if not rx.search(text or ""):
            continue
        known = any(f.get(k) not in (None, "", "unknown", []) for k in keys) or (qid and ans.get(qid) in ("yes", "no"))
        if not known:
            return True
    return False
