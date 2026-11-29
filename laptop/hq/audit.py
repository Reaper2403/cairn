"""G6/G7: audit-and-teach (GLOBAL §5). Sample posts' edge-model decisions from ClickHouse, let Neon re-decide with the SAME
§7.1 input + laptop/cc/tools.json, compare (tool-call equivalence), queue disagreements for human review, and export
confirmed edge mistakes as Distil top-up rows (scrubbed) to distil/coordinator/topups/."""
from __future__ import annotations

import json
import random
import re
import time
from concurrent.futures import ThreadPoolExecutor

from . import ch, config, db, neon

ORDER = ["update_case", "request_human", "play_phrase", "ask_victim", "set_checkin", "brief_team", "merge_reports", "resume_autopilot"]
VICTIM = {"play_phrase", "ask_victim", "set_checkin"}
KEY_ARGS = {"update_case": ("priority",), "play_phrase": ("phrase_id", "lang"), "ask_victim": ("question_id",), "brief_team": ("team", "priority"),
            "merge_reports": ("b",)}
ETA = re.compile(r"\b(ETA|arriv|in \d+ ?min|\d+ minutes away|gleich da|Minuten)\b", re.I)
SCRUB_MAX = 90


def tools() -> list[dict]:
    return json.loads(config.TOOLS_PATH.read_text())


def system_prompt() -> str:
    try:
        return json.loads(config.JOB_DESCRIPTION.read_text())["task_description"]
    except Exception:
        return (config.LAPTOP_DIR / "cc" / "prompts" / "coordinator_v0.txt").read_text()


# ------------------------------------------------------------------ comparison (same metric family as COMMAND §16 / Distil)
def norm(calls: list[dict]) -> list[dict]:
    out = []
    for c in calls or []:
        a = c.get("arguments")
        if isinstance(a, str):
            try:
                a = json.loads(a)
            except ValueError:
                a = {}
        out.append({"name": c.get("name"), "arguments": a or {}})
    return out


def eff_priority(inp: dict, calls: list[dict]) -> int:
    p = inp["case"].get("priority") or 3
    for c in calls:
        if c["name"] == "update_case" and isinstance(c["arguments"].get("priority"), int):
            p = min(p, c["arguments"]["priority"])
    return p


def safety_flags(inp: dict, calls: list[dict]) -> list[str]:
    """COMMAND §9 rules re-checked on the edge decision (mirrors distil/coordinator/check_rules.py)."""
    e, c = [], inp["case"]
    teams = {t["id"] for t in inp.get("teams", [])}
    names = [x["name"] for x in calls]
    if len(set(names)) < len(names):
        e.append("dup tool")
    for x in calls:
        n, a = x["name"], x["arguments"]
        if "id" in a and a["id"] != c["id"]:
            e.append("wrong case id")
        if n == "update_case" and isinstance(a.get("priority"), int) and a["priority"] > (c.get("priority") or 3):
            e.append("lowered priority")
        if n == "brief_team" and a.get("team") not in teams:
            e.append("team not in input")
        if n == "play_phrase" and a.get("lang") != ((c.get("watch") or {}).get("lang") or "en"):
            e.append("wrong lang")
        if n in VICTIM and (c.get("quiet") or c.get("autopilot") is False):
            e.append(f"{n} while quiet/owned")
        if n in VICTIM and c.get("channel") == "report":
            e.append(f"{n} on report case")
        if n == "ask_victim":
            if c.get("open_question"):
                e.append("ask with open question")
            q = a.get("question_id")
            if any(f"ask {q} -> yes" in h or f"ask {q} -> no" in h for h in c.get("history", [])):
                e.append(f"re-ask {q}")
        for k in ("reason", "text", "summary"):
            if isinstance(a.get(k), str) and ETA.search(a[k]):
                e.append(f"ETA in {k}")
    return e


def compare(inp: dict, edge: list[dict], neon_calls: list[dict]) -> tuple[bool, list[str]]:
    flags = []
    en, nn = {c["name"] for c in edge}, {c["name"] for c in neon_calls}
    if en != nn:
        if nn - en:
            flags.append("edge missed " + ",".join(sorted(nn - en)))
        if en - nn:
            flags.append("edge extra " + ",".join(sorted(en - nn)))
    else:
        for c in edge:
            o = next(x for x in neon_calls if x["name"] == c["name"])
            for k in KEY_ARGS.get(c["name"], ()):
                if c["arguments"].get(k) != o["arguments"].get(k):
                    flags.append(f"{c['name']}.{k}: edge {c['arguments'].get(k)} vs neon {o['arguments'].get(k)}")
    pe, pn = eff_priority(inp, edge), eff_priority(inp, neon_calls)
    if pe != pn:
        flags.append(f"priority: edge P{pe} vs neon P{pn}")
    for s in safety_flags(inp, edge):
        flags.append("safety: " + s)
    agree = not flags
    return agree, flags


# ------------------------------------------------------------------ Neon re-decision
def neon_decide(inp: dict) -> tuple[list[dict], dict]:
    from google.genai import types
    funcs = [{"name": t["function"]["name"], "description": t["function"]["description"], "parameters": t["function"]["parameters"]} for t in tools()]
    cfg = neon.gen_config(funcs, system_prompt(), temperature=0.0)
    t0 = time.time()
    resp = neon.client().models.generate_content(model=config.GEMINI_MODEL, contents=[types.Content(role="user", parts=[
        types.Part.from_text(text=json.dumps(inp, ensure_ascii=False, separators=(",", ":")))])], config=cfg)
    calls = [{"name": c.name, "arguments": neon._plain(c.args or {})} for c in (resp.function_calls or [])]
    for c in calls:   # JSON numbers come back as floats
        for k, v in list(c["arguments"].items()):
            if isinstance(v, float) and v.is_integer() and k in ("priority", "minutes", "others_present"):
                c["arguments"][k] = int(v)
    calls.sort(key=lambda c: ORDER.index(c["name"]) if c["name"] in ORDER else 99)
    return calls, {"latency_ms": int((time.time() - t0) * 1000), "text": None if calls else (resp.text or "")[:200]}


# ------------------------------------------------------------------ sampler
def sample(post: str, n: int) -> list[dict]:
    since = db.kv_get(f"audit_since:{post}", 0)
    rows = ch.query("""
SELECT event_id, toUnixTimestamp64Milli(ts) / 1000 AS t, payload, source AS row_source, model_version
FROM events FINAL
WHERE site = {post:String} AND kind = 'decision' AND JSONExtractString(payload, 'source') = 'model'
  AND ts > fromUnixTimestamp64Milli(toInt64({since:Float64} * 1000))
ORDER BY ts DESC LIMIT 400""", {"post": post, "since": float(since)})
    done = {r["decision_id"] for r in db.rows("SELECT decision_id FROM audit_item WHERE post=?", (post,))}
    cand = []
    for r in rows:
        try:
            d = json.loads(r["payload"])
        except ValueError:
            continue
        if d.get("decision_id") in done or not d.get("input"):
            continue
        d["_ts"], d["_sim"] = r["t"], r["row_source"] == "sim"
        cand.append(d)
    p1 = [d for d in cand if eff_priority(d["input"], norm(d.get("calls"))) == 1 or d["input"]["case"].get("priority") == 1]
    rest = [d for d in cand if d not in p1]
    rng = random.Random(f"{post}:{int(time.time() // 900)}")
    pick = p1[:n] + rng.sample(rest, min(len(rest), max(0, n - len(p1))))
    if rows:
        db.kv_set(f"audit_since:{post}", max(r["t"] for r in rows))
    return pick[:n]


def _audit_one(post: str, d: dict) -> dict | None:
    inp, edge = d["input"], norm(d.get("calls"))
    try:
        nc, meta = neon_decide(inp)
    except Exception as e:
        neon.STATUS["last_error"] = f"audit: {type(e).__name__}: {e}"[:300]
        return None
    agree, flags = compare(inp, edge, nc)
    aid = db.new_id("au-")
    db.ex("INSERT OR IGNORE INTO audit_item(id,decision_id,post,case_id,decision_ts,model_version,simulated,input,edge_calls,neon_calls,agree,flags,status,created_ts) "
          "VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
          (aid, d["decision_id"], post, d.get("case_id"), d["_ts"], d.get("model_version"), int(d["_sim"]), json.dumps(inp, ensure_ascii=False),
           json.dumps(edge, ensure_ascii=False), json.dumps(nc, ensure_ascii=False), int(agree), json.dumps(flags), "agree" if agree else "pending", time.time()))
    neon.log_cloud({"type": "audit", "audit_id": aid, "post": post, "decision_id": d["decision_id"], "edge_calls": edge, "neon_calls": nc,
                    "agree": agree, "flags": flags, "latency_ms": meta["latency_ms"]}, config.GEMINI_MODEL)
    return {"id": aid, "agree": agree, "flags": flags}


_running = {"on": False}


def run_audit(post: str | None = None, n: int | None = None) -> dict:
    if _running["on"]:
        return {"ok": False, "error": "audit already running"}
    _running["on"] = True
    t0, res = time.time(), {}
    try:
        for p in ([post] if post else list(config.POSTS)):
            last = db.kv_get(f"audit_last:{p}", 0)
            hour = db.one("SELECT count(*) n FROM audit_item WHERE post=? AND created_ts > ?", (p, time.time() - 3600))["n"]
            budget = min(n or config.AUDIT_SAMPLE_N, config.AUDIT_PER_POST_HOUR - hour)
            if budget <= 0 or (not post and time.time() - last < config.AUDIT_MIN_GAP_S):
                res[p] = {"skipped": "rate limit"}
                continue
            picks = sample(p, budget)
            with ThreadPoolExecutor(config.AUDIT_PARALLEL) as ex:
                out = [r for r in ex.map(lambda d: _audit_one(p, d), picks) if r]
            db.kv_set(f"audit_last:{p}", time.time())
            res[p] = {"audited": len(out), "disagree": sum(1 for r in out if not r["agree"])}
    finally:
        _running["on"] = False
    db.log_run("audit", int((time.time() - t0) * 1000), True, {"post": post, "n": n}, res)
    return {"ok": True, "result": res}


# ------------------------------------------------------------------ review + health + export
def queue(status: str = "pending") -> list[dict]:
    items = db.rows("SELECT * FROM audit_item WHERE status=? ORDER BY decision_ts DESC LIMIT 50", (status,))
    out = []
    for it in items:
        inp = json.loads(it["input"])
        out.append({"id": it["id"], "post": it["post"], "case_id": it["case_id"], "decision_ts": it["decision_ts"], "model_version": it["model_version"],
                    "simulated": bool(it["simulated"]), "event": inp.get("event"), "case_priority": inp["case"].get("priority"),
                    "edge_calls": json.loads(it["edge_calls"]), "neon_calls": json.loads(it["neon_calls"]), "flags": json.loads(it["flags"]),
                    "status": it["status"], "verdict": it["verdict"]})
    return out


def _valid_calls(calls) -> list[dict]:
    schema = {t["function"]["name"]: t["function"]["parameters"] for t in tools()}
    calls = norm(calls)
    for c in calls:
        s = schema.get(c["name"])
        if not s:
            raise ValueError(f"unknown tool {c['name']}")
        for r in s.get("required", []):
            if r not in c["arguments"]:
                raise ValueError(f"{c['name']}.{r} missing")
        for k in c["arguments"]:
            if k not in s["properties"]:
                raise ValueError(f"{c['name']}.{k} unknown")
    calls.sort(key=lambda c: ORDER.index(c["name"]))
    return calls


def review(aid: str, verdict: str, corrected=None) -> dict:
    if verdict not in ("edge", "neon", "both"):
        raise ValueError("verdict must be edge|neon|both")
    it = db.one("SELECT * FROM audit_item WHERE id=?", (aid,))
    if not it:
        raise ValueError("no such audit item")
    corr = _valid_calls(corrected) if (verdict == "neon" and corrected) else None
    db.ex("UPDATE audit_item SET status='reviewed', verdict=?, corrected_calls=?, reviewed_ts=? WHERE id=?",
          (verdict, json.dumps(corr) if corr else None, time.time(), aid))
    return {"ok": True, "id": aid, "verdict": verdict}


MIN_SAMPLE = 10   # below this an agreement % is not shown (too few decisions to mean anything)


def model_label(post: str) -> str:
    """Display name of a post's AI: the simulated posts have no real model."""
    if config.POSTS.get(post, {}).get("simulated", post != config.LIVE_SITE):
        return "simulated post · Coordinator (simulated)"
    return "CAIRN Coordinator 2B (distilled)"


def health() -> dict:
    since = time.time() - 7200
    posts = []
    for p in config.POSTS:
        its = db.rows("SELECT agree, status, verdict, model_version, decision_ts FROM audit_item WHERE post=? AND created_ts > ? ORDER BY decision_ts", (p, since))
        if not its:
            posts.append({"post": p, "agreement_pct": None, "audited": 0, "flagged": 0, "confirmed": 0, "model_version": None, "model_label": model_label(p), "sample_n": 0})
            continue
        # 'edge' or 'both' verdicts count as agreement after human review
        ok = sum(1 for i in its if i["agree"] or i["verdict"] in ("edge", "both"))
        posts.append({"post": p, "agreement_pct": round(100 * ok / len(its)) if len(its) >= MIN_SAMPLE else None, "sample_n": len(its),
                      "model_label": model_label(p), "audited": len(its), "flagged": sum(1 for i in its if not i["agree"]),
                      "confirmed": sum(1 for i in its if i["verdict"] == "neon"), "model_version": its[-1]["model_version"]})
    n = db.one("SELECT count(*) n FROM audit_item WHERE verdict='neon' AND exported IS NULL")["n"]
    return {"posts": posts, "next_topup_rows": n, "pending_review": db.one("SELECT count(*) n FROM audit_item WHERE status='pending'")["n"]}


def scrub(v):
    """Privacy scrubber (GLOBAL §5.6): drop any free-text field longer than 90 chars (recursively)."""
    if isinstance(v, dict):
        return {k: scrub(x) for k, x in v.items() if not (isinstance(x, str) and len(x) > SCRUB_MAX)}
    if isinstance(v, list):
        return [scrub(x) for x in v if not (isinstance(x, str) and len(x) > SCRUB_MAX)]
    return v


def to_row(inp: dict, calls: list[dict]) -> dict:
    inp = scrub(inp)
    inp.get("case", {}).get("facts", {}).pop("transcript", None)
    msg = {"role": "assistant", "tool_calls": [{"id": f"call_{i + 1}", "type": "function", "function": {"name": c["name"], "arguments": c["arguments"]}}
                                                for i, c in enumerate(calls)]}
    if not calls:
        msg = {"role": "assistant", "content": "NO_ACTION"}
    return {"messages": [{"role": "user", "content": json.dumps(inp, ensure_ascii=False, separators=(",", ":"))}, msg]}


def export_topups() -> dict:
    items = db.rows("SELECT * FROM audit_item WHERE verdict='neon' AND exported IS NULL ORDER BY decision_ts")
    if not items:
        return {"ok": True, "rows": 0, "file": None}
    config.TOPUP_DIR.mkdir(parents=True, exist_ok=True)
    path = config.TOPUP_DIR / f"hq_audit_{time.strftime('%Y%m%d-%H%M')}.jsonl"
    with open(path, "a", encoding="utf-8") as f:
        for it in items:
            calls = json.loads(it["corrected_calls"]) if it["corrected_calls"] else json.loads(it["neon_calls"])
            f.write(json.dumps(to_row(json.loads(it["input"]), calls), ensure_ascii=False) + "\n")
    meta = path.with_suffix(".meta.json")
    old = json.loads(meta.read_text()) if meta.exists() else {"rows": 0, "simulated_rows": 0, "decision_ids": []}
    old["rows"] += len(items)
    old["simulated_rows"] += sum(i["simulated"] for i in items)
    old["decision_ids"] += [i["decision_id"] for i in items]
    old["note"] = "Rows from simulated posts (source=sim) are exercise data: use them for pipeline tests or mutator seeds, not as real-world evidence."
    meta.write_text(json.dumps(old, indent=1))
    db.ex(f"UPDATE audit_item SET exported=? WHERE id IN ({','.join('?' * len(items))})", (path.name, *[i["id"] for i in items]))
    return {"ok": True, "rows": len(items), "file": str(path.relative_to(config.REPO)), "simulated_rows": sum(i["simulated"] for i in items)}
