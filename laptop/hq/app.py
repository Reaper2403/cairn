"""G1/G5: CAIRN HQ API on :8010 (GLOBAL §6). Read-mostly; CORS * for the standalone dashboard (diagrams/global_view/).

    cd laptop && hq/.venv/bin/uvicorn hq.app:app --port 8010

Cloud calls (ClickHouse, Gemini, Tavily) only happen while `uplink` is on (POST /api/uplink {"on":false} to cut it).
"""
from __future__ import annotations

import asyncio
import json
import threading
import time

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles

from . import audit, config, db, neon, relay, sources, tools_ch

app = FastAPI(title="CAIRN HQ", version="0.1")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["GET", "POST"], allow_headers=["*"])
STATE = {"uplink": config.UPLINK_DEFAULT, "valley_error": None, "last_rows": None, "auto": True}


def _need_uplink():
    if not STATE["uplink"]:
        raise HTTPException(409, "uplink is off: HQ makes no cloud calls")


def _bg(fn, *a):
    threading.Thread(target=fn, args=a, daemon=True).start()


# ------------------------------------------------------------------ state
def live_drift(v: dict | None = None) -> dict:
    """{kpi: (assessed, now)} for the live post's numbers that changed since the last assessment ({} if none)."""
    snap = (db.kv_get("summary") or {}).get("live_kpis") or {}
    if not snap:
        return {}
    try:
        v = v or tools_ch.valley()
    except Exception:
        return {}
    cur = neon.live_kpis(v)
    return {k: (snap.get(k), cur.get(k)) for k in snap if k in cur and snap.get(k) != cur.get(k)}


def retire_contradicted() -> None:
    """A proposal the current data contradicts is withdrawn (e.g. 'no contact with Sinzig' while Sinzig is connected)."""
    if not STATE["uplink"]:
        return
    try:
        v = tools_ch.valley()
    except Exception:
        return
    # reprioritise: drop cases already at the target priority, closed, or covered by an approved proposal; drop the proposal if none are left
    cases = {(c["post"], c["id"]): c for c in v["cases"]}
    covered = set()
    for p in db.rows("SELECT args FROM proposal WHERE status='approved' AND type='reprioritise'"):
        a = json.loads(p["args"])
        covered |= {(a.get("post"), i) for i in a.get("case_ids") or []}
    for p in db.rows("SELECT id, args FROM proposal WHERE status='pending' AND type='reprioritise'"):
        a = json.loads(p["args"])
        keep = [i for i in a.get("case_ids") or [] if (a.get("post"), i) not in covered and (c := cases.get((a.get("post"), i))) and c["open"] and c["priority"] > a.get("to_priority", 1)]
        if not keep:
            db.ex("UPDATE proposal SET status='superseded', decided_ts=? WHERE id=?", (time.time(), p["id"]))
        elif keep != a.get("case_ids"):
            a["dropped_case_ids"] = [i for i in a["case_ids"] if i not in keep]
            a["case_ids"] = keep
            db.ex("UPDATE proposal SET args=? WHERE id=?", (json.dumps(a), p["id"]))
    # a pending resource move that takes from the live post is re-checked against its feed now (same rules as the validator)
    lp = v["posts"].get(config.LIVE_SITE) or {}
    if lp.get("live_feed"):
        for p in db.rows("SELECT id, args FROM proposal WHERE status='pending' AND type='preposition'"):
            if json.loads(p["args"]).get("from_post") == config.LIVE_SITE and ((lp.get("teams_free") or 0) == 0 or (lp.get("p1_waiting_no_team") or 0) > 0):
                db.ex("UPDATE proposal SET status='superseded', decided_ts=? WHERE id=?", (time.time(), p["id"]))
    for p in db.rows("SELECT id, type, args, status FROM proposal WHERE status IN ('pending','approved') AND type='blind_spot'"):
        post = json.loads(p["args"]).get("post")
        vp = v["posts"].get(post) if post else None
        if vp and (vp.get("connected") or (not vp.get("live_feed") and vp["last_sync_age_min"] is not None and vp["last_sync_age_min"] < 5)):
            db.ex("UPDATE proposal SET status=?, decided_ts=? WHERE id=?", ("superseded" if p["status"] == "pending" else "resolved", time.time(), p["id"]))


def hq_state() -> dict:
    retire_contradicted()
    drift = live_drift() if STATE["uplink"] else {}
    zones = [{"id": z["id"], "polygon": json.loads(z["polygon"]), "hazard": z["hazard"], "level": z["level"], "outlook": z["outlook"],
              "rationale": z["rationale"], "sources": json.loads(z["sources"] or "[]"), "confidence": z["confidence"], "status": z["status"],
              "proposal_id": z["proposal_id"]}
             for z in db.rows("SELECT * FROM risk_zone WHERE status IN ('proposed','approved') ORDER BY created_ts DESC LIMIT 12")]
    props = [{"id": p["id"], "type": p["type"], "args": json.loads(p["args"]), "rationale": p["rationale"], "confidence": p["confidence"],
              "status": p["status"], "created_ts": p["created_ts"], "decided_ts": p["decided_ts"], "sources": json.loads(p["sources"] or "[]"),
              "relay": relay.status(p) if p["status"] == "approved" else None,
              "live_changed": bool(drift) and p["status"] == "pending" and config.LIVE_SITE in relay.targets(p["type"], json.loads(p["args"])) and p["type"] not in ("risk_zone",)}
             for p in db.rows("SELECT * FROM proposal WHERE status='pending' OR (status='approved' AND decided_ts > ?) ORDER BY status='approved', rank, created_ts DESC LIMIT 12", (time.time() - 3600,))]
    summ = db.kv_get("summary") or {}
    last = db.kv_get("last_fusion") or {}
    return {"schema": "cairn.hqstate.v1", "ts": int(time.time()), "uplink": STATE["uplink"], "summary": summ.get("text", ""),
            "risk_zones": zones, "proposals": props, "audit": audit.health(), "sources": sources.listing(),
            "assessment": {k: summ.get(k) for k in ("data_ts", "post_p1", "post_age", "ts", "searches", "findings", "headline", "tools", "sources_used",
                                                   "filtered", "new_sources", "withdrawn", "rounds", "model", "rejected")},
            "assessment_stale": bool(summ.get("stale")),
            "assessment_out_of_date": {k: {"assessed": a, "now": b} for k, (a, b) in drift.items()},
            # additive, read-only extras for the dashboard (not part of the frozen core keys)
            "model": {"name": config.GEMINI_MODEL, "available": neon.STATUS["available"] if neon.STATUS["available"] is not None else (last.get("ok") if last else None), "running": neon.STATUS["running"],
                      "last_error": neon.STATUS["last_error"], "last_assessed_ts": summ.get("ts") or last.get("ts"), "last_run": last}}


DASHBOARD = config.REPO / "diagrams" / "global_view"
if DASHBOARD.is_dir():   # the HQ dashboard is also served here, so http://localhost:8010/ shows it
    app.mount("/hq", StaticFiles(directory=DASHBOARD, html=True), name="hq")


@app.get("/", include_in_schema=False)
def root():
    return RedirectResponse("/hq/")


@app.get("/api/hq_state")
def get_state():
    return hq_state()


@app.get("/api/maps_config.js")
def maps_config():
    """Browser Maps key from .env (GOOGLE_MAPS_KEY) for the local dashboard; only used when config.js left it empty."""
    import os
    k = os.environ.get("GOOGLE_MAPS_KEY", "")
    js = f"if (!window.CAIRN_MAPS_KEY) window.CAIRN_MAPS_KEY = {json.dumps(k)};" if k else "/* no GOOGLE_MAPS_KEY in .env */"
    return Response(js, media_type="application/javascript", headers={"Cache-Control": "no-store"})


@app.get("/api/case")
def get_case(post: str, id: str):
    """Plain-language timeline for one case (structured facts only, no transcripts)."""
    if not STATE["uplink"]:
        raise HTTPException(409, "uplink is off")
    if post not in config.POSTS:
        raise HTTPException(404, "unknown post")
    return tools_ch.case_timeline(post, id)


CLOSED_KEEP_S = 30 * 60   # closed cases leave the map 30 min after their last row


@app.get("/api/valley")
def get_valley():
    """Posts + anonymised case positions for the HQ map, from ClickHouse Cloud (FINAL). Positions are approximate (street-node sector)."""
    if not STATE["uplink"]:
        return {"schema": "cairn.hqvalley.v1", "uplink": False, "posts": [], "cases": []}
    try:
        v = tools_ch.valley()
        STATE["valley_error"] = None
    except Exception as e:
        STATE["valley_error"] = f"{type(e).__name__}"
        return JSONResponse({"schema": "cairn.hqvalley.v1", "uplink": True, "error": STATE["valley_error"], "posts": [], "cases": []}, status_code=503)
    keys = ("id", "post", "channel", "priority", "open", "needs_human", "body_state", "still_min", "trapped", "injury", "hazards", "first_ts", "last_ts", "contact_min", "lat", "lng", "simulated")
    tot = sum(p["rows"] for p in v["posts"].values())
    return {"schema": "cairn.hqvalley.v1", "ts": int(v["ts"]), "uplink": True, "query_ms": v["query_ms"], "rows_total": tot,
            "posts": list(v["posts"].values()),
            "cases": [{k: c[k] for k in keys} for c in v["cases"] if c["open"] or time.time() - (c["last_ts"] or 0) < CLOSED_KEEP_S],
            "positions": "approximate: street-node sector + deterministic offset (events carry no coordinates)"}


# ------------------------------------------------------------------ actions
@app.post("/api/proposal/{pid}")
async def decide_proposal(pid: str, req: Request):
    body = await req.json()
    act = body.get("action")
    if act not in ("approve", "dismiss"):
        raise HTTPException(400, "action must be approve|dismiss")
    p = db.one("SELECT * FROM proposal WHERE id=?", (pid,))
    if not p:
        raise HTTPException(404, "no such proposal")
    st = "approved" if act == "approve" else "dismissed"
    db.ex("UPDATE proposal SET status=?, decided_ts=? WHERE id=?", (st, time.time(), pid))
    if p["type"] == "risk_zone":
        db.ex("UPDATE risk_zone SET status=?, decided_ts=? WHERE proposal_id=?", (st, time.time(), pid))
    if STATE["uplink"]:
        _bg(neon.log_cloud, {"type": "proposal_decision", "proposal_id": pid, "proposal_type": p["type"], "status": st, "by": "hq_operator"}, "human")
    return {"ok": True, "id": pid, "status": st}


@app.post("/api/audit/{aid}")
async def review_audit(aid: str, req: Request):
    body = await req.json()
    try:
        return audit.review(aid, body.get("verdict"), body.get("corrected_calls"))
    except ValueError as e:
        raise HTTPException(400, str(e))


@app.get("/api/audit")
def audit_queue(status: str = "pending"):
    return {"items": audit.queue(status)}


@app.post("/api/audit_run")
def audit_run(post: str | None = None, n: int | None = None):
    _need_uplink()
    _bg(audit.run_audit, post, n)
    return {"ok": True, "started": True}


@app.post("/api/export_topups")
def export_topups():
    return audit.export_topups()


@app.post("/api/source")
async def add_source(req: Request):
    """Upload an image/PDF as the raw request body. Headers: Content-Type, X-Title, X-Publisher, X-Georef (optional)."""
    data = await req.body()
    mime = (req.headers.get("content-type") or "").split(";")[0].strip()
    try:
        d = sources.upload(data, mime, req.headers.get("x-title", ""), req.headers.get("x-publisher", ""), req.headers.get("x-georef", ""))
    except ValueError as e:
        raise HTTPException(400, str(e))
    return {"ok": True, "id": d["id"], "kind": d["kind"]}


@app.post("/api/source/demo_flood_map")
def add_demo_map():
    d = sources.add_demo_flood_map()
    return {"ok": True, "id": d["id"], "simulated": True}


@app.post("/api/source/tavily")
def pull_tavily():
    _need_uplink()
    return sources.tavily_pull()


@app.post("/api/reassess")
def reassess(wait: bool = False):
    _need_uplink()
    last = db.kv_get("last_fusion") or {}
    if time.time() - last.get("ts", 0) < config.FUSION_MIN_GAP_S and not wait:
        return {"ok": False, "error": f"rate limit: 1 run per {config.FUSION_MIN_GAP_S // 60} min", "last": last}
    if wait:
        return neon.run_fusion("reassess")
    _bg(neon.run_fusion, "reassess")
    return {"ok": True, "started": True}


@app.post("/api/uplink")
async def set_uplink(req: Request):
    body = await req.json()
    STATE["uplink"] = bool(body.get("on"))
    return {"uplink": STATE["uplink"]}


@app.get("/api/hq_outbox")
def hq_outbox(post: str):
    """HQ requests for a post (G8, user-approved 2026-11-28): approved proposals the post has not finished or declined.
    The command centre polls this while its HQ link is on and answers via `hq_requests` in its /api/hq_feed."""
    alias = {config.LIVE_SITE, "cc-1"} if post in ("cc-1", config.LIVE_SITE) and tools_ch._live_feed() else {post}
    target = config.LIVE_SITE if config.LIVE_SITE in alias else post   # the live command centre may still sync as 'cc-1'
    return {"post": target, "items": relay.outbox(target)}


def demo_reset() -> dict:
    """Live post only (cc-5 Sinzig): forget its cases, journeys and HQ requests; the simulated posts are untouched."""
    live, now = config.LIVE_SITE, time.time()
    withdrawn = 0
    for p in db.rows("SELECT * FROM proposal WHERE status IN ('pending','approved')"):
        a = json.loads(p["args"] or "{}")
        tg = relay.targets(p["type"], a)
        if live in tg and p["type"] not in ("risk_zone", "blind_spot") or tg == [live]:
            db.ex("UPDATE proposal SET status='withdrawn', decided_ts=? WHERE id=?", (now, p["id"]))
            withdrawn += 1
    with db._lock:
        n_kv = db.conn().execute("DELETE FROM kv WHERE k LIKE 'first_seen:%' OR k LIKE 'relay:%'").rowcount
    db.kv_set(f"demo_reset:{live}", now)   # shared warnings approved before this are not re-sent to the live post
    tools_ch._LAST_UP.update(feed=None, ts=None)
    relay._feed_cache.update(t=0, reqs={})
    summ = db.kv_get("summary")
    if summ:
        db.kv_set("summary", dict(summ, stale=True))
    started = False
    if STATE["uplink"] and not neon.STATUS.get("running"):
        _bg(neon.run_fusion, "demo_reset")
        started = True
    return {"ok": True, "post": live, "withdrawn": withdrawn, "kv_cleared": n_kv, "reassess_started": started, "ts": now}


@app.post("/api/demo_reset")
def post_demo_reset():
    """Called by the command centre's 'Reset demo' (best effort). Keeps the assessment history but marks it stale."""
    return demo_reset()


@app.get("/api/live_case/{case_id}")
def live_case(case_id: str):
    """HQ-side hops of a live-post case: when HQ first got it, HQ requests that name it and their status."""
    hops = []
    fs = db.kv_get(f"first_seen:{case_id}")
    if fs:
        hops.append({"t": fs, "hop": "synced", "text": "Reached HQ (Sinzig's link was on)", "by": "HQ"})
    for p in db.rows("SELECT * FROM proposal WHERE status IN ('approved','pending')"):
        a = json.loads(p["args"])
        if case_id in (a.get("case_ids") or []) and (a.get("post") in (config.LIVE_SITE, None)):
            if p["status"] == "pending":
                hops.append({"t": p["created_ts"], "hop": "proposal", "text": "AI proposal: " + relay.title(p["type"], a), "by": "HQ AI"})
            else:
                hops.append({"t": p["decided_ts"], "hop": "hq_request", "text": "HQ request sent: " + relay.title(p["type"], a), "by": "HQ duty officer"})
                st = relay.status(p, config.LIVE_SITE)
                if st.get("ts"):
                    hops.append({"t": st["ts"], "hop": st["status"], "text": st["text"], "by": "Sinzig operator"})
    return {"id": case_id, "hops": sorted(hops, key=lambda h: h["t"] or 0)}


# ------------------------------------------------------------------ background loop: fusion on sync bursts / every 10 min, audits
async def loop():
    await asyncio.sleep(3)
    while True:
        try:
            if STATE["uplink"] and STATE["auto"]:
                v = await asyncio.to_thread(tools_ch.valley, "events", True)
                rows = sum(p["rows"] for p in v["posts"].values())
                last = db.kv_get("last_fusion") or {}
                burst = STATE["last_rows"] is not None and rows - STATE["last_rows"] >= 200
                due = time.time() - last.get("ts", 0) > config.FUSION_EVERY_S
                drift = live_drift(v)
                if drift and not (burst or due) and time.time() - last.get("ts", 0) > config.FUSION_MIN_GAP_S and not neon.STATUS["running"]:
                    _bg(neon.run_fusion, "live_changed")
                if (burst or due) and time.time() - last.get("ts", 0) > config.FUSION_MIN_GAP_S and not neon.STATUS["running"]:
                    _bg(neon.run_fusion, "sync_burst" if burst else "timer")
                STATE["last_rows"] = rows
                if burst or due:
                    _bg(audit.run_audit, None, None)
        except Exception as e:
            STATE["valley_error"] = f"{type(e).__name__}"
        await asyncio.sleep(30)


@app.on_event("startup")
async def _start():
    db.conn()
    asyncio.create_task(loop())
