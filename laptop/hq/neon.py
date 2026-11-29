"""G3: Gemini Neon situation fusion (GLOBAL §4). Function calling with automatic calling OFF; HQ drives the tool loop."""
from __future__ import annotations

import json
import os
import threading
import time
import uuid

from . import ch, config, db, sources, tools_ch, validator

FUNCS = json.loads((config.HQ_DIR / "schemas" / "fusion_functions.json").read_text())
QUERY_NAMES = {f["name"] for f in FUNCS["query_tools"]}
SYSTEM = """You are the head-of-operations analyst at CAIRN's regional HQ for the Ahr valley flood (Kreis Ahrweiler).
Command posts cc-1..cc-5 each triage their own streets with a small offline model and sync to HQ when their uplink is up.
Your job: reason ACROSS posts, official documents and images, and propose actions for humans to approve.

Work like this:
1. Call the query tools (posts_overview, data_age, team_status, cases_in_area, trend) to read the valley state. Never guess numbers.
2. Read the attached sources (official bulletins, PDFs, flood-extent images; each has a source id like s1).
   You decide whether that is enough. If you need fresher or more specific official information (gauge levels, warnings,
   road closures, shelters for a named place), call search_official_sources with a focused query (max 3 per assessment).
   Each source lists its year/archive flag. If a key fact (gauge level, warning level, road closure) comes only from an
   archive page or one with an unknown publication date (treat "unknown" like archive), search for a current official
   source before relying on it. If the search finds nothing current, say the figure is from an archive report.
   Check publication dates: say "archive report" for old pages; never present an old page as a current warning.
3. State 2-4 key findings with `finding`: ONE line each, key number first ("19 P1 at Bad Neuenahr · 0 free teams"),
   citing the tool results or source ids it rests on. Never write coordinates; use place names ("between Bad Neuenahr and Sinzig").
4. Output at most 5 proposals, most important first (risk_zone, reprioritise, preposition, blind_spot), each with
   `because` = the finding ids that led to it. Keep reasons short (≤ 15 words, numbers first). Then call situation_summary
   exactly once: `headline` = one sentence ≤ 20 words with the key numbers, `text` ≤ 400 characters.
   You have at most 6 rounds: gather data in 1-3 rounds, then make ALL finding, proposal and situation_summary calls
   together in one turn (findings first; reference them as f1, f2... in the order you state them). Findings ≤ 160 chars.

Rules (proposals that break them are rejected):
- Every proposal cites numbers from tool results or a source id. water/fire/gas zones need at least one source id.
- If a post's data_age is above 30 min (or it never synced), say "stale" when you mention it.
- Outlook is about hazards only. Never promise a rescue or arrival time to anyone.
- A resource move must state its cost to the giving post in the reason, e.g. "Sinzig keeps 0 free teams for its 3
  life-threatening cases". Moves that leave a post with life-threatening cases and no free team are rejected unless you say so.
- Do not re-propose cases that are already at the target priority or covered by an approved proposal (see open_proposals).
- Never lower a priority. reprioritise only raises open cases to P1 or P2 (use case ids returned by cases_in_area).
- Polygons: 3-20 [lat,lng] points inside lat 50.48-50.61, lng 6.93-7.36, not self-intersecting. Prefer shapes taken from an
  uploaded flood-extent map (use its stated geo-reference) over invented shapes.
- Posts marked simulated are part of the exercise; treat their data like any other but do not invent data for them.
- Sinzig is the real post (live_feed=true). Use data_age's "connection" field for it: "connected", or "link off, data n min
  old" (its HQ link is switched off: work offline-first from the last data, say so, do not call it out of contact).
  Call the simulated posts "the simulated posts", never "live posts".
- Sinzig's resources are its listed teams (team_status, e.g. Team 1, Team 2): name them; it has no boats. Never take a
  team from a post that has life-threatening cases still waiting for a team (p1_waiting_no_team > 0).
- Resource moves between simulated posts are exercise concepts (relayed by radio).
- Be concise; operators read this under stress.
- Write for a civil-protection duty officer, not an engineer: name posts by place ("Altenahr", "Bad Neuenahr-Ahrweiler"),
  never "cc-1"; say "life-threatening (P1)", "urgent (P2)", "no contact for 40 min", "awaiting a decision", "no movement
  for 30 min"; never use field names (still_long, needs_human, uplink, events/min). Cite sources as [s1]."""

_lock = threading.Lock()
STATUS = {"model": config.GEMINI_MODEL, "available": None, "last_error": None, "last_run_ts": None, "running": False}


_client = {}


def client():
    """One cached client: the SDK closes its HTTP client when a Client object is garbage-collected."""
    from google import genai
    if "c" not in _client:
        key = os.environ.get("GEMINI_API_KEY")
        if not key:
            raise RuntimeError("GEMINI_API_KEY not set")
        _client["c"] = genai.Client(api_key=key)
    return _client["c"]


def declarations(funcs: list[dict]):
    from google.genai import types
    return [types.FunctionDeclaration(name=f["name"], description=f["description"], parameters_json_schema=f["parameters"]) for f in funcs]


THINKING = {"level": "low"}   # keeps each request inside the 60 s timeout; set to None if the model rejects it


def gen_config(funcs, system: str, temperature: float = config.NEON_TEMPERATURE):
    from google.genai import types
    extra = {"thinking_config": types.ThinkingConfig(thinking_level=THINKING["level"])} if THINKING["level"] else {}
    return types.GenerateContentConfig(**extra,
        system_instruction=system, temperature=temperature, tools=[types.Tool(function_declarations=declarations(funcs))],
        automatic_function_calling=types.AutomaticFunctionCallingConfig(disable=True),
        tool_config=types.ToolConfig(function_calling_config=types.FunctionCallingConfig(mode="AUTO")),
        http_options=types.HttpOptions(timeout=config.NEON_TIMEOUT_S * 1000))


def _plain(v):
    """proto/MapComposite → plain JSON types."""
    if isinstance(v, dict) or hasattr(v, "items"):
        return {k: _plain(x) for k, x in dict(v).items()}
    if isinstance(v, (list, tuple)):
        return [_plain(x) for x in v]
    if isinstance(v, float) and v.is_integer() and abs(v) < 1e9:
        return v  # keep floats (coordinates); ints are fixed per field below
    return v


def _ints(name: str, a: dict) -> dict:
    for k in ("to_priority", "minutes"):
        if isinstance(a.get(k), float) and a[k].is_integer():
            a[k] = int(a[k])
    return a


def log_cloud(kind_payload: dict, model_version: str) -> None:
    """Mirror HQ decisions to ClickHouse Cloud (kind hq_decision, site hq)."""
    try:
        v = int(time.time() * 1000)
        ch.insert([{"site": config.HQ_SITE, "event_id": uuid.uuid4().hex, "ts": time.time(), "node": "hq", "case_id": "", "kind": "hq_decision",
                    "payload": json.dumps(kind_payload, default=str, ensure_ascii=False), "source": "gemini", "model_version": model_version, "version": v}])
    except Exception as e:  # logging must never break the loop
        STATUS["last_error"] = f"cloud log: {e!r}"[:200]


def _context(v: dict) -> tuple[str, dict]:
    posts = {s: {"name": p["name"], "lat": p["lat"], "lng": p["lng"], "simulated": p["simulated"]} for s, p in config.POSTS.items()}
    active = db.rows("SELECT id, hazard, level, outlook, polygon FROM risk_zone WHERE status='approved'")
    openp = db.rows("SELECT id, type, args, status FROM proposal WHERE status IN ('pending','approved') ORDER BY created_ts DESC LIMIT 14")
    txt = {"valley_bbox": config.BBOX, "posts": posts, "now_local": time.strftime("%H:%M"),
           "approved_risk_zones": [{"id": z["id"], "hazard": z["hazard"], "level": z["level"], "outlook": z["outlook"], "polygon": json.loads(z["polygon"])} for z in active],
           "open_proposals": [{"id": p["id"], "type": p["type"], "status": p["status"], "args": json.loads(p["args"])} for p in openp]}
    stale = {s for s, p in v["posts"].items() if p["last_sync_age_min"] is None or p["last_sync_age_min"] > config.STALE_MIN}
    ctx = {"posts": v["posts"], "cases": {(c["post"], c["id"]): c for c in v["cases"]}, "stale": stale, "sources": set()}
    return json.dumps(txt, ensure_ascii=False), ctx


def _store(name: str, a: dict, run_id: str, rank: int) -> str:
    now = time.time()
    if name == "risk_zone":
        for z in db.rows("SELECT * FROM risk_zone WHERE status IN ('proposed','approved') AND hazard=?", (a["hazard"],)):
            if validator.zone_overlap(json.loads(z["polygon"]), a["polygon"]) > 0.5:   # duplicate: merge into it
                if z["status"] == "proposed":
                    db.ex("UPDATE risk_zone SET polygon=?, level=?, outlook=?, rationale=?, sources=?, confidence=? WHERE id=?",
                          (json.dumps(a["polygon"]), a["level"], a["outlook"], a["rationale"], json.dumps(a["sources"]), a["confidence"], z["id"]))
                    db.ex("UPDATE proposal SET args=?, rationale=?, confidence=?, sources=?, run_id=?, rank=? WHERE id=?",
                          (json.dumps(a), a["rationale"], a["confidence"], json.dumps(a["sources"]), run_id, rank, z["proposal_id"]))
                return z["proposal_id"]
        pid, zid = db.new_id("p-"), db.new_id("z-")
        db.ex("INSERT INTO risk_zone VALUES(?,?,?,?,?,?,?,?,?,?,?,?)", (zid, pid, json.dumps(a["polygon"]), a["hazard"], a["level"], a["outlook"],
                                                                         a["rationale"], json.dumps(a["sources"]), a["confidence"], "proposed", now, None))
        a = dict(a, zone_id=zid)
        db.ex("INSERT INTO proposal VALUES(?,?,?,?,?,?,?,?,?,?,?,?)", (pid, run_id, name, None, json.dumps(a), a["rationale"], a["confidence"],
                                                                        json.dumps(a["sources"]), "pending", now, None, rank))
        return pid
    key = validator.proposal_key(name, a)
    for p in db.rows("SELECT * FROM proposal WHERE status='pending' AND type=?", (name,)):
        if validator.proposal_key(name, json.loads(p["args"])) == key:
            db.ex("UPDATE proposal SET args=?, rationale=?, confidence=?, run_id=?, rank=? WHERE id=?",
                  (json.dumps(a), a.get("reason", ""), a.get("confidence"), run_id, rank, p["id"]))
            return p["id"]
    pid = db.new_id("p-")
    db.ex("INSERT INTO proposal VALUES(?,?,?,?,?,?,?,?,?,?,?,?)", (pid, run_id, name, a.get("post") or a.get("to_post"), json.dumps(a), a.get("reason", ""),
                                                                    a.get("confidence"), json.dumps(a.get("sources") or []), "pending", now, None, rank))
    return pid


def _brief(name: str, args: dict, out) -> str:
    """One-line summary of a real tool result (shown as an input chip)."""
    try:
        if name == "posts_overview":
            ps = out["posts"]
            return f"{len(ps)} posts' synced cases: " + ", ".join(f"{p['name'].split('-')[0].replace('Bad Neuenahr', 'Bad Neuenahr')} {p['p1_open']} P1" for p in ps)
        if name == "data_age":
            return "Data age per post: " + ", ".join(f"{config.POSTS[p['post']]['name'].split('-')[0]} {p.get('connection') or ('stale' if p['stale'] else 'ok')}" for p in out["posts"])
        if name == "team_status":
            return "Teams: " + ", ".join(f"{config.POSTS[p['post']]['name'].split('-')[0]} {sum(t['status'] == 'free' for t in p['teams'])} free" for p in out["posts"])
        if name == "cases_in_area":
            return f"Cases in area: {out['count']} open"
        if name == "trend":
            return f"Trend {config.POSTS.get(args.get('post'), {}).get('name', args.get('post'))}: {sum(r['new_p1'] for r in out['series'])} new P1 in {args.get('minutes', 120)} min"
    except Exception:
        pass
    return name


LIVE_KEYS = ("p1_open", "teams_free", "p1_waiting_no_team")


def live_kpis(v: dict) -> dict:
    """The live post's numbers the assessment used: if they change, the assessment is out of date."""
    p = v["posts"].get(config.LIVE_SITE) or {}
    return {k: p.get(k) for k in LIVE_KEYS} if p.get("live_feed") else {}


def run_fusion(trigger: str = "manual") -> dict:
    """One situation-fusion run. Returns a summary dict; everything is logged to hq.sqlite and ClickHouse (kind hq_decision)."""
    from google.genai import types
    if not _lock.acquire(blocking=False):
        return {"ok": False, "error": "a fusion run is already in progress"}
    STATUS["running"] = True
    t0 = time.time()
    run_id = db.new_id("fu-")
    trace, accepted, rejected, summary = [], [], [], None
    try:
        v = tools_ch.valley(fresh=True)
        ctx_text, ctx = _context(v)
        prev_ts = (db.kv_get("last_fusion") or {}).get("ts", 0)
        src_parts, src_list = sources.parts_for_neon()
        filtered = list(sources.LAST_FILTERED)
        new_sources = [s_["id"] for s_ in src_list if (db.one("SELECT fetched_ts FROM doc WHERE id=?", (s_["id"],)) or {}).get("fetched_ts", 0) > prev_ts]
        tool_log = []
        ctx["sources"] = {s["id"] for s in src_list}
        user_parts = [types.Part.from_text(text="Static context (JSON):\n" + ctx_text),
                      types.Part.from_text(text="Sources (JSON list; each is attached below in the same order):\n" + json.dumps(src_list, ensure_ascii=False))]
        user_parts += src_parts
        user_parts.append(types.Part.from_text(text=f"Trigger: {trigger}. Assess the valley now and propose."))
        contents = [types.Content(role="user", parts=user_parts)]
        cfg = gen_config(FUNCS["query_tools"] + FUNCS["output_functions"], SYSTEM)
        cli = client()
        n_out, n_search, searches, findings, headline = 0, 0, [], {}, None
        ctx["findings"] = findings
        for rnd in range(config.MAX_TOOL_ROUNDS):
            r0 = time.time()
            resp = cli.models.generate_content(model=config.GEMINI_MODEL, contents=contents, config=cfg)
            STATUS["available"] = True
            calls = list(resp.function_calls or [])
            trace.append({"round": rnd, "latency_ms": int((time.time() - r0) * 1000), "text": (resp.text or "")[:2000] if not calls else None,
                          "calls": [{"name": c.name, "args": _plain(c.args or {})} for c in calls]})
            if not calls:
                break
            contents.append(resp.candidates[0].content)
            parts = []
            for c in calls:
                args = _ints(c.name, _plain(c.args or {}))
                if c.name == "search_official_sources":
                    if n_search >= 3:
                        out = {"error": "search limit reached (3 per assessment); use what you have"}
                    else:
                        n_search += 1
                        try:
                            found = sources.search_once(str(args.get("query", "")))
                            ctx["sources"] |= {f["id"] for f in found}
                            out = {"results": found} if found else {"results": [], "note": "nothing on the allowed official domains"}
                        except Exception as e:
                            out = {"error": f"search failed: {type(e).__name__}"}
                        searches.append({"query": args.get("query"), "why": args.get("why"), "found": [f["id"] for f in out.get("results", [])] if isinstance(out, dict) else []})
                        tool_log.append({"round": rnd, "name": c.name, "args": args, "brief": f"searched: {args.get('query')} → {len(searches[-1]['found'])} official pages"})
                elif c.name in QUERY_NAMES:
                    try:
                        out = tools_ch.TOOLS[c.name](**args)
                    except Exception as e:
                        out = {"error": f"{type(e).__name__}: {e}"[:300]}
                    trace[-1].setdefault("results", []).append({"name": c.name, "bytes": len(json.dumps(out, default=str))})
                    tool_log.append({"round": rnd, "name": c.name, "args": args, "brief": _brief(c.name, args, out)})
                else:
                    verdict, clean = validator.validate(c.name, args, ctx)
                    if verdict == "ok" and c.name not in ("situation_summary", "finding") and n_out >= config.MAX_PROPOSALS:
                        verdict = "rejected:max_5_proposals"
                    if verdict == "ok" and c.name == "finding":
                        fid = f"f{len(findings) + 1}"
                        findings[fid] = clean
                        ctx["findings"] = findings
                        out = {"accepted": True, "finding_id": fid}
                    elif verdict == "ok" and c.name == "situation_summary":
                        summary = clean["text"]
                        headline = clean.get("headline")
                        out = {"accepted": True}
                    elif verdict == "ok":
                        n_out += 1
                        pid = _store(c.name, clean, run_id, n_out)
                        accepted.append({"name": c.name, "id": pid, "args": clean})
                        out = {"accepted": True, "proposal_id": pid}
                    else:
                        rejected.append({"name": c.name, "verdict": verdict, "args": args})
                        out = {"accepted": False, "reason": verdict, "hint": "fix and call again, or skip"}
                parts.append(types.Part.from_function_response(name=c.name, response=_plain(out) if isinstance(out, dict) else {"result": out}))
                if getattr(c, "id", None):
                    parts[-1].function_response.id = c.id
            contents.append(types.Content(role="user", parts=parts))
        withdrawn = 0
        if accepted or summary:   # the new assessment replaces older open proposals that it did not re-confirm
            withdrawn = db.one("SELECT count(*) n FROM proposal WHERE status='pending' AND run_id != ?", (run_id,))["n"]
            db.ex("UPDATE proposal SET status='superseded', decided_ts=? WHERE status='pending' AND run_id != ?", (time.time(), run_id))
            db.ex("UPDATE risk_zone SET status='superseded', decided_ts=? WHERE status='proposed' AND proposal_id IN "
                  "(SELECT id FROM proposal WHERE status='superseded')", (time.time(),))
        if summary or findings or accepted:   # stamp the data snapshot the AI saw, so the dashboard can show the same figures and their age
            db.kv_set("summary", {"text": summary or (db.kv_get("summary") or {}).get("text", ""), "ts": time.time(), "run_id": run_id, "data_ts": v["ts"], "searches": searches,
                                  "findings": findings, "headline": headline, "tools": tool_log, "sources_used": src_list, "filtered": filtered,
                                  "new_sources": new_sources, "withdrawn": withdrawn, "rounds": len(trace), "model": config.GEMINI_MODEL,
                                  "rejected": [{"name": r["name"], "verdict": r["verdict"]} for r in rejected],
                                  "post_p1": {s_: p_["p1_open"] for s_, p_ in v["posts"].items()},
                                  "post_age": {s_: p_["last_sync_age_min"] for s_, p_ in v["posts"].items()},
                                  "live_kpis": live_kpis(v)})
        ok = True
    except Exception as e:
        ok = False
        STATUS["available"] = False if "404" in str(e) or "not found" in str(e).lower() else STATUS["available"]
        STATUS["last_error"] = f"{type(e).__name__}: {e}"[:300]
        trace.append({"error": STATUS["last_error"]})
    finally:
        STATUS["running"] = False
        _lock.release()
    lat = int((time.time() - t0) * 1000)
    STATUS["last_run_ts"] = time.time()
    db.kv_set("last_fusion", {"ts": time.time(), "run_id": run_id, "ok": ok, "accepted": len(accepted), "rejected": len(rejected), "latency_ms": lat, "trigger": trigger})
    rec = {"run_id": run_id, "trigger": trigger, "trace": trace, "accepted": accepted, "rejected": rejected, "summary": summary,
           "searches": locals().get("searches", [])}
    db.log_run("fusion", lat, ok, {"trigger": trigger, "model": config.GEMINI_MODEL}, rec)
    log_cloud({"type": "fusion", **rec}, config.GEMINI_MODEL)
    return {"ok": ok, "run_id": run_id, "accepted": len(accepted), "rejected": len(rejected), "rejections": [r["verdict"] for r in rejected],
            "summary": summary, "latency_ms": lat, "error": None if ok else STATUS["last_error"]}
