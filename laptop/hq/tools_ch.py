"""G2: HQ query tools over ClickHouse Cloud (GLOBAL §4). Every read uses FINAL. Neon never writes SQL: it calls these.

Case state is derived from the rows any command centre syncs (real or simulated alike):
- priority / facts / needs_human / teams: the latest `decision` row's §7.1 input + its accepted update_case/request_human calls
- body_state / still: the latest `snapshot` row (cairn.watch.v1)
- reached: a `task` row with status done
Events carry no coordinates. A case is placed at its street node's sector (config.POSTS[*].nodes) plus a deterministic
offset, so positions are approximate (sector level) and clearly labelled as such.
"""
from __future__ import annotations

import hashlib
import json
import math
import threading
import time

from . import ch, config

TABLE = "events"
_cache: dict = {}
_lock = threading.Lock()
CACHE_S = 15


def _sites() -> str:
    return ",".join("'" + s + "'" for s in config.POSTS)


def approx_pos(site: str, case_id: str, node: str) -> tuple[float, float]:
    p = config.POSTS.get(site) or {}
    lat, lng = (p.get("nodes") or {}).get(node) or (p.get("lat", 50.54), p.get("lng", 7.1))
    h = int(hashlib.sha1(f"{site}/{case_id}".encode()).hexdigest()[:8], 16)
    ang, d = (h % 3600) / 3600 * 2 * math.pi, 40 + (h >> 12) % 380  # metres
    return (round(lat + math.sin(ang) * d / 111320, 6), round(lng + math.cos(ang) * d / (111320 * math.cos(math.radians(lat))), 6))


def _cases_sql(table: str) -> str:
    return f"""
SELECT site, case_id,
  toUnixTimestamp64Milli(min(ts)) / 1000 AS first_ts,
  toUnixTimestamp64Milli(max(ts)) / 1000 AS last_ts,
  argMaxIf(node, version, node != '' AND kind IN ('beacon','snapshot','watch_event','facts','report','decision')) AS node,
  argMaxIf(JSONExtractRaw(payload, 'input', 'case'), version, kind = 'decision') AS dec_case,
  argMaxIf(JSONExtractRaw(payload, 'input', 'teams'), version, kind = 'decision') AS dec_teams,
  argMaxIf(JSONExtractRaw(payload, 'calls'), version, kind = 'decision') AS dec_calls,
  argMaxIf(JSONExtractRaw(payload, 'validator'), version, kind = 'decision') AS dec_ver,
  argMaxIf(JSONExtractString(payload, 'model_version'), version, kind = 'decision') AS model_version,
  argMaxIf(JSONExtractString(payload, 'snapshot', 'body_state', 'label'), version, kind = 'snapshot') AS body_state,
  argMaxIf(JSONExtractInt(payload, 'snapshot', 'motion', 'still_s'), version, kind = 'snapshot') AS still_s,
  argMaxIf(JSONExtractString(payload, 'urgency'), version, kind = 'report') AS report_urgency,
  argMaxIf(JSONExtractRaw(payload, 'hazards'), version, kind = 'report') AS report_hazards,
  countIf(kind = 'task' AND JSONExtractString(payload, 'status') = 'done') > 0 AS reached,
  toUnixTimestamp64Milli(minIf(ts, kind = 'watch_event' AND JSONExtractString(payload, 'name') IN ('answer', 'check'))) / 1000 AS contact_ts,
  max(source = 'sim') AS simulated
FROM {table} FINAL
WHERE site IN ({_sites()}) AND case_id != ''
GROUP BY site, case_id"""


def _post_sql(table: str) -> str:
    return f"""
SELECT site,
  toUnixTimestamp64Milli(maxIf(ts, kind = 'sync')) / 1000 AS last_sync_ts,
  toUnixTimestamp64Milli(max(ts)) / 1000 AS last_row_ts,
  count() AS rows,
  countIf(ts > now64(3) - INTERVAL 10 MINUTE) AS rows_10min,
  max(source = 'sim') AS simulated
FROM {table} FINAL WHERE site IN ({_sites()}) GROUP BY site"""


def _live_feed():
    try:
        import httpx
        r = httpx.get(config.LIVE_FEED_URL, timeout=1.5)
        j = r.json()
        return j if r.status_code == 200 and j.get("schema") == "cairn.hq.v1" else None
    except Exception:
        return None


_LAST_UP = {"feed": None, "ts": None}


_TEAM_STATES = ("assigned", "accepted", "en_route", "on_way", "on_scene")
_CONTACT_STEPS = ("contact", "answered", "answer", "reply", "contacted")


def _current_incident(c: dict, feed_ts: float) -> dict:
    """One live case reduced to its CURRENT incident. The post moves old hops into previous_journeys; older feeds don't,
    so as a fallback the journey is split at its last 'found' hop. Contact and needs_human come from that incident only."""
    c = dict(c)
    j = sorted(c.get("journey") or [], key=lambda h: h.get("ts") or 0)
    prev = list(c.get("previous_journeys") or [])
    cut = max((i for i, h in enumerate(j) if h.get("step") == "found"), default=0)
    if cut > 0:   # older incidents still inline: fold them into previous_journeys
        prev.append({"closed_ts": j[cut - 1].get("ts"), "journey": j[:cut]})
        j = j[cut:]
    c["journey"], c["previous_journeys"] = j, prev
    start = j[0]["ts"] if j and j[0].get("ts") else None
    contact_hops = [h for h in j if h.get("step") in _CONTACT_STEPS]
    fc = c.get("first_contact_s")
    if contact_hops and start:
        fc = contact_hops[0]["ts"] - start
    elif start and fc is not None and feed_ts - fc < start - 5 and "last_answer_s" not in c:
        fc = None   # first_contact_s is older than this incident: stale
    c["contact_min"] = round(fc / 60, 1) if fc else None
    la = c.get("last_answer_s")
    c["answering"] = bool(contact_hops) or (la is not None and la < 600)
    team = c.get("state") in _TEAM_STATES or any(h.get("step") in ("task", "approved", "assigned", "accepted", "on_way", "en_route") for h in j)
    c["team_on_way"] = team
    c["needs_human"] = bool(c.get("needs_human")) and not team
    return c


def _merge_live_feed(posts: dict, cases: list, now: float) -> None:
    """The live post's feed (aggregates + case summaries) for LIVE_SITE. Offline-first: HQ only takes data the post sends
    while its HQ link (uplink) is on; with the link off HQ keeps the last copy and marks it with its age."""
    f = _live_feed()
    if f and f.get("uplink"):
        _LAST_UP.update(feed=f, ts=now)
        from . import db
        for c in f.get("cases") or []:   # remember when each live case first reached HQ (a journey hop)
            if c.get("channel") != "sim" and not db.kv_get(f"first_seen:{c['id']}"):
                db.kv_set(f"first_seen:{c['id']}", now)
    link_on = bool(f and f.get("uplink"))
    f = f if link_on else _LAST_UP["feed"]
    if not f:
        if config.LIVE_SITE in posts:
            posts[config.LIVE_SITE]["link"] = "off"
        return
    site = config.LIVE_SITE
    cases[:] = [c for c in cases if c["post"] != site]
    for c in f.get("cases") or []:
        c = _current_incident(c, f.get("ts") or now)
        lat, lng = approx_pos(site, c["id"], "sim" if c.get("channel") == "sim" else "P1")
        op = c.get("state") not in ("closed", "reached")   # same rule as the dashboard (sim.js liveOpen)
        cases.append({"id": c["id"], "post": site, "channel": c.get("channel"), "priority": c.get("priority") or 3, "state": c.get("state"), "open": op,
                      "needs_human": c["needs_human"], "body_state": None, "still_min": 0, "trapped": "unknown", "injury": [], "hazards": [],
                      "first_ts": now - (c.get("last_seen_s") or 0), "last_ts": now, "contact_min": c["contact_min"], "answering": c["answering"],
                      "team_on_way": c["team_on_way"],
                      "model_version": None, "lat": lat, "lng": lng, "simulated": c.get("channel") == "sim" or bool(c.get("simulated")), "live_feed": True})
    oc = [c for c in cases if c["post"] == site and c["open"]]
    teams = [dict(t) for t in f.get("teams") or []]
    # a team named in an open case's current-incident task/accept hop is busy, whatever an older team row says
    import re
    on_task = set()
    for c in f.get("cases") or []:
        ci = _current_incident(c, f.get("ts") or now)
        if ci.get("state") in ("closed", "reached") or not ci["team_on_way"]:
            continue
        for h in ci["journey"]:
            if h.get("step") in ("task", "accepted", "assigned", "approved"):
                on_task.update(re.findall(r"[Tt]eam\s*(\w+)", f"{h.get('text') or ''} {h.get('by') or ''}"))
    for t in teams:
        if str(t.get("id")) in on_task and t.get("status") != "busy":
            t["status"] = "busy"
    age = 0.0 if link_on else round((now - (_LAST_UP["ts"] or now)) / 60, 1)
    posts[site].update({"has_data": True, "live_feed": True, "connected": link_on, "link": "on" if link_on else "off", "last_sync_age_min": age,
                        "p1_waiting_no_team": f.get("p1_waiting_no_team", (f.get("kpis") or {}).get("p1_waiting_no_team")), "located_total": len([c for c in cases if c["post"] == site]),
                        "open_by_priority": {str(k): sum(1 for c in oc if c["priority"] == k) for k in (1, 2, 3)},
                        "p1_open": sum(1 for c in oc if c["priority"] == 1), "needs_human": sum(1 for c in oc if c["needs_human"]),
                        "teams": [{"id": t.get("id"), "status": t.get("status"), **({"simulated": True} if t.get("simulated") else {})} for t in teams],
                        "teams_free": sum(1 for t in teams if t.get("status") == "free"), "teams_busy": sum(1 for t in teams if t.get("status") == "busy"),
                        "events_per_min": f.get("events_per_min", 0)})
    # needs_human / p1_waiting_no_team are derived from the same per-case state as the table (not the post's KPI copy)
    posts[site]["p1_waiting_no_team"] = sum(1 for c in oc if c["priority"] == 1 and not c.get("team_on_way"))


def _j(s, default):
    try:
        return json.loads(s) if s else default
    except (ValueError, TypeError):
        return default


def valley(table: str = TABLE, fresh: bool = False) -> dict:
    """One consistent read of the valley (cached CACHE_S seconds). Returns {'ts', 'query_ms', 'posts': {site: …}, 'cases': [...]}."""
    with _lock:
        c = _cache.get(table)
        if c and not fresh and time.time() - c["ts"] < CACHE_S:
            return c
    t0 = time.time()
    rows = ch.query(_cases_sql(table))
    prow = {r["site"]: r for r in ch.query(_post_sql(table))}
    now = time.time()
    cases, teams_by_site = [], {}
    for r in rows:
        dc, calls, ver = _j(r["dec_case"], {}), _j(r["dec_calls"], []), _j(r["dec_ver"], [])
        pr, nh = dc.get("priority") or 3, bool(dc.get("needs_human"))
        facts = dict(dc.get("facts") or {})
        for i, call in enumerate(calls):
            ok = i < len(ver) and str(ver[i].get("verdict", "ok")) == "ok"
            if not ok:
                continue
            a = call.get("arguments") or {}
            if call.get("name") == "update_case" and isinstance(a.get("priority"), int) and a["priority"] < pr:
                pr = a["priority"]
            if call.get("name") == "update_case":
                facts.update(a.get("fields") or {})
            if call.get("name") == "request_human":
                nh = True
        if not dc and r["report_urgency"]:
            pr = {"high": 1, "med": 2}.get(r["report_urgency"], 3)
        state = "reached" if r["reached"] else (dc.get("state") or "open")
        lat, lng = approx_pos(r["site"], r["case_id"], r["node"])
        teams = _j(r["dec_teams"], None)
        if teams is not None and r["last_ts"] >= teams_by_site.get(r["site"], (0, None))[0]:
            teams_by_site[r["site"]] = (r["last_ts"], teams)
        w = dc.get("watch") or {}
        cases.append({"id": r["case_id"], "post": r["site"], "channel": dc.get("channel") or ("report" if r["case_id"].startswith("R-") else "watch"),
                      "priority": pr, "state": state, "open": state not in ("reached", "closed"), "needs_human": nh,
                      "body_state": r["body_state"] or w.get("body_state"), "still_min": int((r["still_s"] or 0) // 60) or w.get("still_min") or 0,
                      "trapped": facts.get("trapped", "unknown"), "injury": facts.get("injury") or [],
                      "hazards": _j(r["report_hazards"], []), "first_ts": r["first_ts"], "last_ts": r["last_ts"],
                      "contact_min": round((r["contact_ts"] - r["first_ts"]) / 60, 1) if r["contact_ts"] and r["contact_ts"] > r["first_ts"] else None,
                      "model_version": r["model_version"], "lat": lat, "lng": lng, "simulated": bool(r["simulated"])})
    posts = {}
    for site, p in config.POSTS.items():
        pr_ = prow.get(site)
        oc = [c for c in cases if c["post"] == site and c["open"]]
        teams = (teams_by_site.get(site) or (0, []))[1] or []
        last_sync = pr_["last_sync_ts"] if pr_ and pr_["last_sync_ts"] and pr_["last_sync_ts"] > 0 else None
        posts[site] = {"post": site, "name": p["name"], "lat": p["lat"], "lng": p["lng"], "simulated": bool(pr_["simulated"]) if pr_ else p["simulated"],
                       "has_data": bool(pr_), "rows": pr_["rows"] if pr_ else 0, "live_feed": False, "link": None, "p1_waiting_no_team": None,
                       "open_by_priority": {str(k): sum(1 for c in oc if c["priority"] == k) for k in (1, 2, 3)},
                       "p1_open": sum(1 for c in oc if c["priority"] == 1), "needs_human": sum(1 for c in oc if c["needs_human"]),
                       "located_total": sum(1 for c in cases if c["post"] == site),
                       "teams_free": sum(1 for t in teams if t.get("status") == "free"), "teams_busy": sum(1 for t in teams if t.get("status") == "busy"),
                       "teams": [{"id": t.get("id"), "status": t.get("status"), **({"simulated": True} if t.get("simulated") else {})} for t in teams],
                       "last_sync_ts": last_sync, "last_sync_age_min": round((now - last_sync) / 60, 1) if last_sync else None,
                       "events_per_min": round((pr_["rows_10min"] if pr_ else 0) / 10, 1)}
    _merge_live_feed(posts, cases, now)
    out = {"ts": now, "query_ms": int((time.time() - t0) * 1000), "posts": posts, "cases": cases}
    with _lock:
        _cache[table] = out
    return out


# ---------------------------------------------------------------- the five tools Neon may call (GLOBAL §4)
def posts_overview(table: str = TABLE) -> dict:
    v = valley(table)
    keys = ("post", "name", "simulated", "live_feed", "link", "p1_waiting_no_team", "open_by_priority", "p1_open", "needs_human", "teams_free", "teams_busy", "last_sync_age_min", "events_per_min", "located_total")
    return {"posts": [{k: p[k] for k in keys} for p in v["posts"].values()], "as_of": int(v["ts"])}


def cases_in_area(lat_min: float, lat_max: float, lng_min: float, lng_max: float, table: str = TABLE, limit: int = 40) -> dict:
    v = valley(table)
    sel = [c for c in v["cases"] if c["open"] and lat_min <= c["lat"] <= lat_max and lng_min <= c["lng"] <= lng_max]
    sel.sort(key=lambda c: (c["priority"], -c["still_min"]))
    keys = ("id", "post", "priority", "body_state", "still_min", "trapped", "injury", "hazards", "lat", "lng")
    return {"count": len(sel), "cases": [{k: c[k] for k in keys} for c in sel[:limit]], "truncated": len(sel) > limit,
            "note": "anonymised; positions approximate (street-node sector)"}


def trend(post: str, minutes: int = 120, table: str = TABLE) -> dict:
    minutes = max(10, min(int(minutes), 360))
    if post not in config.POSTS:
        return {"error": f"unknown post {post}"}
    rows = ch.query(f"""
SELECT toStartOfTenMinutes(ts) AS b,
  uniqExactIf(case_id, kind IN ('beacon','report')) AS new_cases,
  uniqExactIf(case_id, kind = 'decision' AND has(arrayMap(x -> JSONExtractInt(x, 'arguments', 'priority'),
      arrayFilter(x -> JSONExtractString(x, 'name') = 'update_case', JSONExtractArrayRaw(payload, 'calls'))), 1)) AS new_p1,
  countIf(kind = 'task' AND JSONExtractString(payload, 'status') = 'done') AS reached
FROM {table} FINAL WHERE site = {{post:String}} AND ts > now64(3) - toIntervalMinute({{m:UInt32}})
GROUP BY b ORDER BY b""", {"post": post, "m": minutes})
    return {"post": post, "bucket_min": 10, "series": [{"t": r["b"].strftime("%H:%M"), "new_cases": r["new_cases"], "new_p1": r["new_p1"], "reached": r["reached"]} for r in rows]}


def team_status(table: str = TABLE) -> dict:
    v = valley(table)
    return {"posts": [{"post": s, "teams": p["teams"]} for s, p in v["posts"].items()]}


def data_age(table: str = TABLE) -> dict:
    v = valley(table)
    out = []
    for s, p in v["posts"].items():
        age = p["last_sync_age_min"]
        out.append({"post": s, "last_sync_age_min": age, "stale": age is None or age > config.STALE_MIN, "never_synced": not p["has_data"],
                    "connection": ("connected" if p.get("connected") else f"link off, data {age} min old") if p.get("live_feed") else "link off, no data yet" if p.get("link") == "off" else "connected" if age is not None and age < 5 else "no contact"})
    return {"posts": out, "stale_threshold_min": config.STALE_MIN}


TOOLS = {"posts_overview": posts_overview, "cases_in_area": cases_in_area, "trend": trend, "team_status": team_status, "data_age": data_age}


def case_timeline(post: str, case_id: str, table: str = TABLE) -> dict:
    """Plain-language timeline for one case from its synced rows (FINAL). Structured facts only: no transcripts or voice."""
    rows = ch.query(f"""
SELECT toUnixTimestamp64Milli(ts) / 1000 AS t, kind, node, payload FROM {table} FINAL
WHERE site = {{post:String}} AND case_id = {{cid:String}} AND kind IN ('beacon','report','decision','approval','task','watch_event')
ORDER BY ts, version""", {"post": post, "cid": case_id})
    ev, pr, asked, contact, last_task = [], 3, set(), False, None
    label = {1: "life-threatening (P1)", 2: "urgent (P2)", 3: "stable (P3)"}
    plain = lambda x: (x or "").replace("still_long", "no movement for a long time").replace("needs human", "needs a person to decide")
    for r in rows:
        p = _j(r["payload"], {})
        t, k = r["t"], r["kind"]
        if k == "beacon" and not ev:
            ev.append((t, "reported", "Watch signal picked up by a rescuer's phone" + (f" (street team {r['node'][1:]})" if (r["node"] or "").startswith("P") else "")))
        elif k == "report" and not ev:
            hz = ", ".join(p.get("hazards") or [])
            ev.append((t, "reported", f"Rescuer report: {p.get('people', 1)} people" + (f", hazards: {hz}" if hz else "")))
        elif k == "watch_event":
            name, args = p.get("name") or "", p.get("args") or []
            if name == "answer" and len(args) >= 3 and args[1] in ("yes", "no") and not contact:
                contact = True
                ev.append((t, "contact", f"First contact: victim answered by {args[2] if len(args) > 2 else 'watch'}"))
            elif name == "check" and args and args[0] == "no_response":
                ev.append((t, "warn", "No response to a check-in"))
            elif name == "sos":
                ev.append((t, "warn", "SOS pressed on the watch"))
        elif k == "decision":
            calls = p.get("calls") or []
            ver = p.get("validator") or []
            if not ev:
                ev.append((t, "reported", "Case opened"))
            first_dec = not any(k_ == "triage" for _, k_, _x in ev)
            for i, c in enumerate(calls):
                if i < len(ver) and ver[i].get("verdict") != "ok":
                    continue
                a = c.get("arguments") or {}
                if c.get("name") == "update_case" and isinstance(a.get("priority"), int) and a["priority"] < pr:
                    pr = a["priority"]
                    ev.append((t, "triage", f"Triaged {label[pr]}" + (f": {plain(a['reason'])}" if a.get("reason") else "")))
                if c.get("name") == "update_case":
                    first_dec = False
                if c.get("name") == "request_human" and a.get("reason") not in asked:
                    asked.add(a.get("reason"))
                    ev.append((t, "decision", f"Awaiting a decision: {plain(a.get('reason', ''))}"))
            if first_dec:
                pr0 = (p.get("input") or {}).get("case", {}).get("priority") or pr
                pr = min(pr, pr0)
                ev.append((t, "triage", f"Triaged {label[pr]} by the post's AI"))
        elif k == "approval" and p.get("status") == "approved":
            ev.append((t, "team", "Team brief approved by the post operator"))
        elif k == "task":
            st, team = p.get("status"), p.get("team_id") or ""
            if st != last_task:
                last_task = st
                txt = {"sent": f"Team {team} assigned", "accepted": f"Team {team} on the way", "done": f"Reached by team {team}",
                       "declined": f"Team {team} declined"}.get(st)
                if txt:
                    ev.append((t, "ok" if st == "done" else "team", txt))
    v = valley(table)
    c = next((x for x in v["cases"] if x["post"] == post and x["id"] == case_id), None)
    keys = ("id", "post", "channel", "priority", "state", "open", "needs_human", "body_state", "still_min", "trapped", "injury", "hazards", "simulated")
    return {"case": {k: c[k] for k in keys} if c else None, "timeline": [{"t": t, "kind": k, "text": x} for t, k, x in ev][-40:]}
