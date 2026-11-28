"""CAIRN Interpreter benchmark: one deterministic scorer for every model on the master test set.

Same system prompt (task_description from job_description.json), same rows, temperature 0, same
scoring code for base / student (llama-server) / Gemini / teacher predictions. No LLM judge.

Usage:
  python bench.py run   --backend local  --port 8080 --name base-0.8b   [--test test.jsonl] [--limit N]
  python bench.py run   --backend gemini --name gemini                     (GEMINI_API_KEY, GEMINI_MODEL from env)
  python bench.py score --pred results/x.preds.jsonl --name teacher        (score saved outputs)
  python bench.py selftest                                                 (checks the scorer itself)
  python bench.py table                                                    (all results side by side)

Outputs results/<name>.preds.jsonl and results/<name>.report.json.

Scoring per row (fields from PHONE.md §7.1/7.2):
  scalars: exact match (case-insensitive); lists of enums: Jaccard of sets (both empty = 1);
  rescuer `conscious`: exact list match; `location_text`: token-F1 >= 0.6 counts as match.
  row score = mean over the family's fields; invalid JSON or wrong key set = 0 for the row.
Headline metrics: mean field score, exact-row rate, needs_human recall (the costly miss),
invention rate (any value asserted that the reference doesn't have), valid-JSON rate.
"""
import argparse, json, os, re, sys, time
from pathlib import Path

HERE = Path(__file__).parent
RES = HERE / "results"

VICTIM = {"answer": "s", "trapped": "s", "injury": "set", "others_present": "s", "conscious": "s",
          "distress": "s", "lang": "s", "needs_human": "s"}
RESCUER = {"people": "s", "location_text": "loc", "conscious": "list", "injury": "set", "hazards": "set",
           "needs": "set", "urgency": "s", "mentions_watch": "s", "needs_human": "s"}
ENUMS = {"answer": {"yes", "no", "unclear"}, "trapped": {"yes", "no", "unknown"},
         "conscious": {"yes", "no", "unknown"}, "distress": {"low", "med", "high"},
         "lang": {"de", "en", "ar", "other"}, "urgency": {"low", "med", "high"},
         "injury": {"head", "leg", "arm", "bleeding", "breathing", "other"},
         "hazards": {"water", "fire", "gas", "structural", "electrical", "other"},
         "needs": {"medical", "cutting_tools", "boat", "lifting", "more_people", "other"}}


def read_rows(p):
    """Read a jsonl file; fail loudly if it reads empty (iCloud can evict files and return nothing)."""
    t = Path(p).read_text()
    if not t.strip():
        sys.exit(f"{p} read as EMPTY (iCloud eviction?). Re-run once the file is downloaded.")
    return [json.loads(l) for l in t.splitlines() if l.strip()]


def family(user):
    return "rescuer" if json.loads(user).get("speaker") == "rescuer" else "victim"


def parse(text):
    """Return (obj|None, fenced). Strips code fences/think blocks but records that it had to."""
    t = re.sub(r"<think>.*?</think>", "", text or "", flags=re.S).strip()
    fenced = t.startswith("```")
    if fenced:
        t = re.sub(r"^```[a-zA-Z]*\s*|\s*```$", "", t).strip()
    try:
        o = json.loads(t)
        return (o if isinstance(o, dict) else None), fenced
    except Exception:
        return None, fenced


def norm(v):
    return v.strip().lower() if isinstance(v, str) else v


def toks(s):
    return re.findall(r"\w+", (s or "").lower())


def loc_match(p, r):
    if p is None or r is None:
        return float(p is None and r is None)
    a, b = toks(p), toks(r)
    if not a or not b:
        return float(a == b)
    common = sum(min(a.count(w), b.count(w)) for w in set(a))
    if not common:
        return 0.0
    prec, rec = common / len(a), common / len(b)
    return float(2 * prec * rec / (prec + rec) >= 0.6)


def score_row(user, ref_text, pred_text):
    fam = family(user)
    spec = RESCUER if fam == "rescuer" else VICTIM
    ref = json.loads(ref_text)
    pred, fenced = parse(pred_text)
    out = {"family": fam, "valid_json": pred is not None, "fenced": fenced, "fields": {},
           "inventions": [], "ref_nh": ref.get("needs_human") is True}
    if pred is None:
        out.update(score=0.0, exact=False, keys_ok=False, pred_nh=None, enum_ok=False)
        return out
    out["keys_ok"] = set(pred) == set(spec)
    enum_ok = True
    for k, kind in spec.items():
        p, r = pred.get(k), ref.get(k)
        if kind == "s":
            s = float(type(p) is type(r) and norm(p) == norm(r)) if not isinstance(p, (list, dict)) else 0.0
        elif kind == "loc":
            s = loc_match(p, r)
        elif kind == "list":
            s = float(isinstance(p, list) and [norm(x) for x in p] == [norm(x) for x in r])
        else:  # set
            ps = {norm(x) for x in p if isinstance(x, str)} if isinstance(p, list) else None
            rs = {norm(x) for x in r}
            s = 0.0 if ps is None else (1.0 if not ps and not rs else len(ps & rs) / len(ps | rs))
            if ps:
                out["inventions"] += [f"{k}:{x}" for x in ps - rs]
        if k in ENUMS and kind in ("s",) and (not isinstance(p, str) or norm(p) not in ENUMS[k]):
            enum_ok = False
        if k in ENUMS and kind in ("set", "list") and (not isinstance(p, list) or any(norm(x) not in ENUMS[k] for x in p)):
            enum_ok = False
        out["fields"][k] = s
    for k in ("people", "others_present"):
        if k in spec and isinstance(pred.get(k), int) and isinstance(ref.get(k), int) and pred[k] > ref[k]:
            out["inventions"].append(f"{k}:{pred[k]}>{ref[k]}")
    if "mentions_watch" in spec and pred.get("mentions_watch") and not ref.get("mentions_watch"):
        out["inventions"].append("mentions_watch")
    if fam == "victim" and norm(pred.get("answer")) in ("yes", "no") and ref.get("answer") == "unclear":
        out["inventions"].append("answer:forced_yes_no")
    # a wrong key set (extra/missing keys) zeroes the row: the phone parser would reject it
    out["score"] = sum(out["fields"].values()) / len(spec) if out["keys_ok"] else 0.0
    out["exact"] = out["keys_ok"] and all(v == 1.0 for v in out["fields"].values())
    out["pred_nh"] = pred.get("needs_human") is True
    out["enum_ok"] = enum_ok
    return out


def summarize(scored):
    def agg(rows):
        n = len(rows)
        if not n:
            return {}
        nh_pos = [r for r in rows if r["ref_nh"]]
        nh_neg = [r for r in rows if not r["ref_nh"]]
        fields = {}
        for r in rows:
            for k, v in r["fields"].items():
                fields.setdefault(k, []).append(v)
        return {"n": n,
                "score": round(sum(r["score"] for r in rows) / n, 4),
                "exact_row": round(sum(r["exact"] for r in rows) / n, 4),
                "valid_json": round(sum(r["valid_json"] for r in rows) / n, 4),
                "keys_ok": round(sum(bool(r.get("keys_ok")) for r in rows) / n, 4),
                "fenced": sum(r["fenced"] for r in rows),
                "needs_human_recall": round(sum(bool(r["pred_nh"]) for r in nh_pos) / len(nh_pos), 4) if nh_pos else None,
                "needs_human_false_alarm": round(sum(bool(r["pred_nh"]) for r in nh_neg) / len(nh_neg), 4) if nh_neg else None,
                "rows_with_invention": round(sum(bool(r["inventions"]) for r in rows) / n, 4),
                "per_field": {k: round(sum(v) / len(v), 4) for k, v in fields.items()}}
    return {"all": agg(scored), "victim": agg([r for r in scored if r["family"] == "victim"]),
            "rescuer": agg([r for r in scored if r["family"] == "rescuer"])}


def client_for(a):
    from openai import OpenAI
    if a.backend == "gemini":
        key = os.environ.get("GEMINI_API_KEY")
        if not key:
            sys.exit("GEMINI_API_KEY not set (load .env in a subshell)")
        return OpenAI(base_url="https://generativelanguage.googleapis.com/v1beta/openai/", api_key=key), \
            a.model or os.environ.get("GEMINI_MODEL") or "gemini-4-neon"
    return OpenAI(base_url=f"http://127.0.0.1:{a.port}/v1", api_key="EMPTY"), a.model or "local"


def cmd_run(a):
    system = json.loads((HERE / "job_description.json").read_text() or sys.exit("job_description.json read EMPTY"))["task_description"]
    rows = read_rows(a.test)[:a.limit]
    client, model = client_for(a)
    RES.mkdir(exist_ok=True)
    preds, times = [], []
    for i, r in enumerate(rows):
        m = {x["role"]: x["content"] for x in r["messages"]}  # downloaded rows start with a system turn
        user = m["user"]
        t = time.time()
        kw = {}
        if a.backend == "local":
            kw["extra_body"] = {"chat_template_kwargs": {"enable_thinking": False}}
        for attempt in range(4):
            try:
                mt = a.max_tokens or (8192 if a.backend == "gemini" else 400)  # Gemini spends tokens on thinking
                ch = client.chat.completions.create(model=model, temperature=0, max_tokens=mt, messages=[
                    {"role": "system", "content": system}, {"role": "user", "content": user}], **kw).choices[0]
                out, finish = ch.message.content, ch.finish_reason
                break
            except Exception as e:  # rate limits on Gemini
                if attempt == 3:
                    out, finish = "", "error"
                    print(f"row {i}: error {type(e).__name__}", file=sys.stderr)
                time.sleep(2 ** attempt * 2)
        times.append(time.time() - t)
        preds.append({"user": user, "ref": m["assistant"], "pred": out or "", "finish": finish})
    p = RES / f"{a.name}.preds.jsonl"
    p.write_text("".join(json.dumps(x, ensure_ascii=False) + "\n" for x in preds))
    cut = sum(p["finish"] != "stop" for p in preds)
    if cut:
        print(f"WARNING: {cut} rows did not finish cleanly (length/error)", file=sys.stderr)
    report(a.name, preds, model, sorted(times)[len(times) // 2])


def report(name, preds, model=None, median_s=None):
    scored = [score_row(p["user"], p["ref"], p["pred"]) for p in preds]
    s = summarize(scored)
    s["meta"] = {"name": name, "model": model, "median_latency_ms": round(median_s * 1000) if median_s else None,
                 "test_rows": len(preds), "date": time.strftime("%Y-%m-%d %H:%M")}
    (RES / f"{name}.report.json").write_text(json.dumps(s, indent=1))
    al = s["all"]
    print(f"{name}: score {al['score']:.3f} | exact {al['exact_row']:.3f} | json {al['valid_json']:.2f} | "
          f"needs_human recall {al['needs_human_recall']} | invent {al['rows_with_invention']:.2f} | "
          f"victim {s['victim'].get('score')} rescuer {s['rescuer'].get('score')}")


def cmd_score(a):
    RES.mkdir(exist_ok=True)
    report(a.name, read_rows(a.pred))


def cmd_table(a):
    print(f"{'name':24} {'score':>6} {'exact':>6} {'json':>5} {'NHrec':>6} {'invent':>6} {'vict':>6} {'resc':>6} {'ms':>6}")
    for f in sorted(RES.glob("*.report.json")):
        s = json.load(open(f))
        al = s["all"]
        print(f"{s['meta']['name']:24} {al['score']:6.3f} {al['exact_row']:6.3f} {al['valid_json']:5.2f} "
              f"{str(al['needs_human_recall']):>6} {al['rows_with_invention']:6.2f} "
              f"{str(s['victim'].get('score')):>6} {str(s['rescuer'].get('score')):>6} {str(s['meta']['median_latency_ms']):>6}")


def cmd_selftest(a):
    v_user = json.dumps({"asked": "ARE_YOU_HURT", "speaker": "victim", "transcript": "uh... [inaudible]", "lang_hint": "en"})
    v_ref = {"answer": "unclear", "trapped": "unknown", "injury": [], "others_present": 0, "conscious": "unknown",
             "distress": "med", "lang": "en", "needs_human": True}
    r_user = json.dumps({"speaker": "rescuer", "transcript": "two people in the basement of Linden 4"})
    r_ref = {"people": 2, "location_text": "basement of Linden 4", "conscious": ["no", "unknown"], "injury": [],
             "hazards": ["water"], "needs": ["medical"], "urgency": "high", "mentions_watch": None, "needs_human": False}
    J = lambda o: json.dumps(o)
    checks = []
    def chk(label, user, ref, pred, cond):
        r = score_row(user, J(ref), pred)
        ok = cond(r)
        checks.append(ok)
        print(f"{'PASS' if ok else 'FAIL'} {label}: score={r['score']:.3f} inv={r['inventions']}")
    chk("victim identical", v_user, v_ref, J(v_ref), lambda r: r["exact"] and r["score"] == 1)
    chk("victim fenced still parsed", v_user, v_ref, "```json\n" + J(v_ref) + "\n```", lambda r: r["fenced"] and r["score"] == 1)
    chk("victim invalid json", v_user, v_ref, "Sure! here", lambda r: r["score"] == 0 and not r["valid_json"])
    chk("victim forced yes + invented injury + missed needs_human", v_user, v_ref,
        J({**v_ref, "answer": "yes", "injury": ["leg"], "needs_human": False}),
        lambda r: abs(r["score"] - 5 / 8) < 1e-9 and "answer:forced_yes_no" in r["inventions"] and "injury:leg" in r["inventions"] and not r["pred_nh"])
    chk("victim extra key (source) zeroes row", v_user, v_ref, J({**v_ref, "source": "model"}), lambda r: r["score"] == 0)
    chk("rescuer identical", r_user, r_ref, J(r_ref), lambda r: r["exact"])
    chk("rescuer location paraphrase ok", r_user, r_ref, J({**r_ref, "location_text": "the basement of Linden 4"}), lambda r: r["exact"])
    chk("rescuer wrong location", r_user, r_ref, J({**r_ref, "location_text": "roof of Ahrweg 12"}), lambda r: r["fields"]["location_text"] == 0)
    chk("rescuer partial hazards jaccard", r_user, r_ref, J({**r_ref, "hazards": ["water", "gas"]}),
        lambda r: r["fields"]["hazards"] == 0.5 and "hazards:gas" in r["inventions"])
    chk("rescuer people inflated + watch invented", r_user, r_ref, J({**r_ref, "people": 3, "mentions_watch": "4DD0"}),
        lambda r: "people:3>2" in r["inventions"] and "mentions_watch" in r["inventions"])
    chk("rescuer conscious order matters", r_user, r_ref, J({**r_ref, "conscious": ["unknown", "no"]}), lambda r: r["fields"]["conscious"] == 0)
    print(f"{sum(checks)}/{len(checks)} checks passed")
    sys.exit(0 if all(checks) else 1)


ap = argparse.ArgumentParser()
sub = ap.add_subparsers(dest="cmd", required=True)
r = sub.add_parser("run")
r.add_argument("--backend", choices=["local", "gemini"], required=True)
r.add_argument("--name", required=True)
r.add_argument("--model")
r.add_argument("--port", default="8080")
r.add_argument("--test", default=str(HERE / "test.jsonl"))
r.add_argument("--limit", type=int)
r.add_argument("--max-tokens", type=int)
s = sub.add_parser("score")
s.add_argument("--pred", required=True)
s.add_argument("--name", required=True)
sub.add_parser("table")
sub.add_parser("selftest")
a = ap.parse_args()
{"run": cmd_run, "score": cmd_score, "table": cmd_table, "selftest": cmd_selftest}[a.cmd](a)
