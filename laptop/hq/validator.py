"""Validator for Neon's situation-fusion outputs (GLOBAL §4 'Rules for HQ to enforce'). Pure functions."""
from __future__ import annotations

import re

from . import config

HAZARDS = {"water", "structural", "fire", "gas", "electrical", "access", "other"}
LEVELS, OUTLOOKS = {"low", "medium", "high"}, {"now", "next_hour", "next_6h"}
RESOURCES = {"rescue_team", "boat", "medic", "satellite_terminal", "generator", "other"}
NEEDS_SOURCE = {"water", "fire", "gas"}
OUTPUTS = {"finding", "risk_zone", "reprioritise", "preposition", "blind_spot", "situation_summary"}
# Nothing may promise a rescue/arrival time (victims or posts). Hazard outlooks ('next hour') are fine.
PROMISE = [re.compile(p, re.I) for p in (r"\beta\b", r"\barriv\w*\s+(in|within)\s+\d", r"\b(rescue[sd]?|reach(ed)?|extract(ed)?|evacuat\w*)\s+(with)?in\s+\d+\s*(min|h\b|hour)",
                                         r"\bwill be (rescued|reached|there)\b", r"\bgleich da\b", r"\bin \d+\s*minuten\b")]
CITES = re.compile(r"\d")


def _str(a: dict, k: str, n: int, req: bool = True) -> str | None:
    v = a.get(k)
    if v is None:
        return f"{k}:missing" if req else None
    if not isinstance(v, str) or not v.strip():
        return f"{k}:not_string"
    if len(v) > n:
        return f"{k}:too_long"
    return None


def _num01(a: dict, k: str) -> str | None:
    v = a.get(k)
    if not isinstance(v, (int, float)) or isinstance(v, bool) or not 0 <= v <= 1:
        return f"{k}:not_0_1"
    return None


def polygon_error(poly) -> str | None:
    from shapely.geometry import Polygon
    if not isinstance(poly, list) or not 3 <= len(poly) <= 20:
        return "polygon:3_to_20_points"
    pts = []
    for p in poly:
        if not (isinstance(p, (list, tuple)) and len(p) == 2 and all(isinstance(x, (int, float)) for x in p)):
            return "polygon:bad_point"
        lat, lng = float(p[0]), float(p[1])
        b = config.BBOX
        if not (b["lat_min"] <= lat <= b["lat_max"] and b["lng_min"] <= lng <= b["lng_max"]):
            return "polygon:outside_valley"
        pts.append((lng, lat))
    pg = Polygon(pts)
    if not pg.is_valid or pg.area <= 0:
        return "polygon:self_intersecting_or_empty"
    return None


def _names_posts(text: str) -> set[str]:
    return set(re.findall(r"cc-\d", text or ""))


def validate(name: str, a: dict, ctx: dict) -> tuple[str, dict]:
    """→ ('ok', cleaned_args) or ('rejected:<reason>', args). ctx: {'posts': {site: post}, 'cases': {(post,id): case}, 'sources': set, 'stale': set}."""
    if name not in OUTPUTS:
        return f"rejected:unknown_function", a
    if not isinstance(a, dict):
        return "rejected:args_not_object", a
    a = dict(a)
    posts, stale = ctx["posts"], ctx["stale"]
    text = ""
    if name != "finding" and a.get("because") is not None:
        if not isinstance(a["because"], list) or any(f not in ctx.get("findings", {}) for f in a["because"]):
            return "rejected:because:unknown_finding", a
    if name == "finding":
        e = _str(a, "text", 160)
        if e:
            return "rejected:" + e, a
        based = a.get("based_on")
        tools = {"posts_overview", "cases_in_area", "trend", "team_status", "data_age", "search_official_sources"}
        if not isinstance(based, list) or not based or any(b not in ctx["sources"] and b not in tools for b in based):
            return "rejected:based_on:unknown", a
        text = a["text"]
    elif name == "risk_zone":
        for k, allowed in (("hazard", HAZARDS), ("level", LEVELS), ("outlook", OUTLOOKS)):
            if a.get(k) not in allowed:
                return f"rejected:{k}:enum", a
        e = polygon_error(a.get("polygon")) or _str(a, "rationale", 200) or _num01(a, "confidence")
        if e:
            return "rejected:" + e, a
        src = a.get("sources") or []
        if not isinstance(src, list) or any(s not in ctx["sources"] for s in src):
            return "rejected:sources:unknown_id", a
        if a["hazard"] in NEEDS_SOURCE and not src:
            return "rejected:sources:required_for_" + a["hazard"], a
        a["sources"] = src
        text = a["rationale"]
        if not src and not CITES.search(text):
            return "rejected:no_citation", a
    elif name == "reprioritise":
        if a.get("post") not in posts:
            return "rejected:post:unknown", a
        tp = a.get("to_priority")
        if not isinstance(tp, int) or isinstance(tp, bool) or not 1 <= tp <= 2:
            return "rejected:to_priority:1_or_2", a
        e = _str(a, "reason", 160)
        if e:
            return "rejected:" + e, a
        ids = a.get("case_ids")
        if not isinstance(ids, list) or not ids:
            return "rejected:case_ids:missing", a
        keep = [i for i in ids if (a["post"], i) in ctx["cases"] and ctx["cases"][(a["post"], i)]["open"] and ctx["cases"][(a["post"], i)]["priority"] > tp]
        if not keep:
            return "rejected:never_lowers_or_unknown_cases", a  # proposals only raise priority
        a["case_ids"] = keep
        text = a["reason"]
        if not CITES.search(text) and not a.get("zone_id"):
            return "rejected:no_citation", a
    elif name == "preposition":
        if a.get("resource") not in RESOURCES:
            return "rejected:resource:enum", a
        if a.get("from_post") not in posts or a.get("to_post") not in posts or a["from_post"] == a["to_post"]:
            return "rejected:posts", a
        e = _str(a, "reason", 160) or _str(a, "expected_effect", 120) or _num01(a, "confidence")
        if e:
            return "rejected:" + e, a
        text = a["reason"] + " " + a["expected_effect"]
        if not CITES.search(a["reason"]):
            return "rejected:no_citation", a
        give = posts.get(a["from_post"]) or {}
        if give.get("live_feed") and a["resource"] != "rescue_team":
            return "rejected:resource_not_at_post", a          # the live post only has its teams
        if give.get("live_feed") and (give.get("teams_free") or 0) == 0:
            return "rejected:no_free_team_to_send", a
        if (give.get("p1_waiting_no_team") or 0) > 0:
            return "rejected:giving_post_has_p1_waiting", a
        if a["resource"] == "rescue_team" and (give.get("p1_open") or 0) > 0 and (give.get("teams_free") or 0) <= 1:
            # the giving post is left with no free team for its own life-threatening cases: the cost must be stated
            name = config.POSTS.get(a["from_post"], {}).get("name", a["from_post"]).split("-")[0].split()[-1]
            names_giver = re.search(re.escape(a["from_post"]) + "|" + re.escape(name), text, re.I)
            if not (names_giver and re.search(r"\b(leav\w*|keep\w*|cost|without|left with|trade-?off|at the expense)\b", text, re.I)):
                return "rejected:cost_to_giving_post_not_stated", a
    elif name == "blind_spot":
        if a.get("post") is None and a.get("area") is None:
            return "rejected:post_or_area_required", a
        if a.get("post") is not None and a["post"] not in posts:
            return "rejected:post:unknown", a
        if a.get("area") is not None:
            e = polygon_error(a["area"])
            if e:
                return "rejected:area_" + e, a
        e = _str(a, "reason", 160) or _str(a, "suggestion", 120)
        if e:
            return "rejected:" + e, a
        text = a["reason"] + " " + a["suggestion"]
        if not CITES.search(a["reason"]):
            return "rejected:no_citation", a
    elif name == "situation_summary":
        e = _str(a, "text", 400) or _str(a, "headline", 140, req=False)
        if e:
            return "rejected:" + e, a
        text = a["text"]
    if any(p.search(text) for p in PROMISE):
        return "rejected:promises_a_time", a
    named = _names_posts(text) | {a.get(k) for k in ("post", "from_post", "to_post") if a.get(k)}
    for p in named & stale:
        if "stale" not in text.lower():
            return f"rejected:{p}_stale_not_stated", a
    return "ok", a


def proposal_key(name: str, a: dict) -> tuple:
    """Duplicate detection key (merged into an open proposal instead of a new one)."""
    if name == "preposition":
        return (name, a["resource"], a["from_post"], a["to_post"])
    if name == "reprioritise":
        return (name, a["post"])
    if name == "blind_spot":
        return (name, a.get("post") or "area")
    if name == "risk_zone":
        return (name, a["hazard"])
    return (name,)


def zone_overlap(p1, p2) -> float:
    from shapely.geometry import Polygon
    a, b = Polygon([(x[1], x[0]) for x in p1]), Polygon([(x[1], x[0]) for x in p2])
    u = a.union(b).area
    return a.intersection(b).area / u if u else 0.0
