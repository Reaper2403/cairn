"""HQ relay loop (GLOBAL §4 delivery, G8; user-approved 2026-11-28).

AI proposal --(HQ duty officer approves)--> HQ request --(post polls GET /api/hq_outbox)--> post operator Approve/Decline
--> status travels back up in the post's hq_feed (`hq_requests`) --> shown on the HQ card.

The live post (config.LIVE_SITE, Sinzig) answers for real. The simulated posts have no operator, so their requests move
through clearly labelled simulated states and never sit at "awaiting confirmation" forever."""
from __future__ import annotations

import json
import time

from . import config, db, tools_ch

SIM_ACCEPT_S = 45          # a simulated post "accepts" after this long (labelled simulated)
FINAL = {"declined", "done"}
RES = {"rescue_team": "a rescue team", "boat": "a boat", "medic": "a medic", "satellite_terminal": "a satellite terminal",
       "generator": "a generator", "other": "resources"}


def place(post: str | None) -> str:
    return config.POSTS.get(post or "", {}).get("name", post or "")


def plain(t: str) -> str:
    import re
    t = re.sub(r"cc-\d", lambda m: place(m.group(0)), t or "")
    t = re.sub(r"\s*\b(?:flood |danger |risk )?zone z-[0-9a-f]{6,}\b", " (inside the marked danger zone)", t)
    return re.sub(r"\s*\[s\d+(?:,\s*s\d+)*\]", "", t).strip()


def title(kind: str, a: dict) -> str:
    n = len(a.get("case_ids") or [])
    if kind == "reprioritise":
        return f"Raise {n} case{'s' if n != 1 else ''} to {'life-threatening (P1)' if a.get('to_priority') == 1 else 'urgent (P2)'}"
    if kind == "preposition":
        return f"Send {RES.get(a.get('resource'), 'resources')} from {place(a.get('from_post'))} to {place(a.get('to_post'))}"
    if kind == "blind_spot":
        return f"Restore contact with {place(a.get('post')) or 'an area'}"
    if kind == "risk_zone":
        return f"{(a.get('hazard') or 'Danger').capitalize()} danger zone ({a.get('level')} risk, {a.get('outlook', '').replace('_', ' ')})"
    return kind


def targets(kind: str, a: dict) -> list[str]:
    if kind == "risk_zone":
        return list(config.POSTS)
    return [p for p in (a.get("post"), a.get("from_post"), a.get("to_post")) if p]


def outbox(post: str) -> list[dict]:
    out = []
    since = db.kv_get(f"demo_reset:{post}") or 0   # after a demo reset the post gets only requests approved since
    for p in db.rows("SELECT * FROM proposal WHERE status='approved' AND decided_ts > ? ORDER BY decided_ts", (since,)):
        a = json.loads(p["args"])
        if post not in targets(p["type"], a):
            continue
        st = status(p, post)
        if st["status"] in FINAL or (p["type"] in ("risk_zone", "blind_spot") and st["status"] == "accepted" and not st.get("simulated")):
            continue   # done/declined requests and acknowledged warnings leave the outbox
        a = dict(a, **{k + "_name": place(a[k]) for k in ("post", "from_post", "to_post") if a.get(k)})   # CC shows these names
        out.append({"request_id": p["id"], "id": p["id"], "type": p["type"], "args": a, "rationale": plain(p["rationale"] or "")[:300],
                    "kind": p["type"], "title": title(p["type"], a),
                    "detail": plain(a.get("reason") or a.get("rationale") or p["rationale"] or "")[:300],
                    "case_ids": a.get("case_ids") if a.get("post") == post else [], "resource": a.get("resource"),
                    "from_post": a.get("from_post"), "to_post": a.get("to_post"), "approved_ts": p["decided_ts"], "approved_by": "HQ duty officer"})
    return out


_feed_cache = {"t": 0, "reqs": {}}


def _live_requests() -> dict:
    """request_id → latest status from the live post's feed (only while its HQ link is on: offline-first)."""
    if time.time() - _feed_cache["t"] > 4:
        f = tools_ch._live_feed()
        if f and f.get("uplink"):
            reqs = {}
            for r in f.get("hq_requests") or []:   # CC contract: hq_id/reason; ours: request_id/note
                rid = r.get("request_id") or r.get("hq_id")
                if rid:
                    reqs[rid] = dict(r, request_id=rid, note=r.get("note") or r.get("reason"))
            for rid, r in list(reqs.items()):   # remember answers even if the link drops later; never downgrade an answer
                old = db.kv_get(f"relay:{rid}")
                if old and old.get("status") in ("accepted", "declined", "done") and r.get("status") == "received":
                    reqs[rid] = old
                    continue
                db.kv_set(f"relay:{rid}", r)
            _feed_cache["reqs"] = reqs
        _feed_cache["t"] = time.time()
    return _feed_cache["reqs"]


def status(p: dict, post: str | None = None) -> dict:
    """Plain relay status of an approved proposal, for the post it concerns most."""
    a = json.loads(p["args"]) if isinstance(p.get("args"), str) else (p.get("args") or {})
    tg = targets(p["type"], a)
    live = config.LIVE_SITE
    post = post or (live if live in tg else (a.get("to_post") or a.get("post") or (tg[0] if tg else None)))
    if p.get("status") != "approved":
        return {"status": p.get("status"), "text": ""}
    if post == live:
        r = _live_requests().get(p["id"]) or db.kv_get(f"relay:{p['id']}")
        if not r:
            waited = int((time.time() - (p.get("decided_ts") or time.time())) / 60)
            return {"status": "sent", "post": post, "simulated": False,
                    "text": f"Sent to Post {place(post)} · waiting for the post" + (f" ({waited} min)" if waited >= 1 else "")}
        st, ts = r.get("status"), r.get("ts")
        hm = time.strftime("%H:%M", time.localtime(ts)) if ts else ""
        team = f" → Team {r['team']} en route" if r.get("team") and st == "accepted" else ""
        if p["type"] in ("risk_zone", "blind_spot") and st in ("accepted", "done"):
            return {"status": st, "post": post, "simulated": False, "ts": ts, "text": f"{'Zone' if p['type'] == 'risk_zone' else 'Request'} acknowledged by {place(post)} {hm}"}
        txt = {"received": f"Post {place(post)} received it {hm} · deciding",
               "accepted": f"{place(post)} accepted {hm}{team}",
               "declined": f"{place(post)} declined {hm}" + (f": {r['note']}" if r.get("note") else ""),
               "done": f"Done {hm}"}.get(st, f"{place(post)}: {st}")
        return {"status": st, "post": post, "simulated": False, "ts": ts, "note": r.get("note"), "team": r.get("team"), "text": txt}
    # simulated posts: no operator, so labelled simulated states
    age = time.time() - (p.get("decided_ts") or time.time())
    if age < SIM_ACCEPT_S:
        return {"status": "sent", "post": post, "simulated": True, "text": f"Approved (simulated) · sent to Post {place(post)}"}
    hm = time.strftime("%H:%M", time.localtime((p.get("decided_ts") or 0) + SIM_ACCEPT_S))
    extra = " · relay by radio (concept)" if p["type"] == "preposition" else ""
    return {"status": "accepted", "post": post, "simulated": True, "text": f"{place(post)} accepted {hm} (simulated){extra}"}
