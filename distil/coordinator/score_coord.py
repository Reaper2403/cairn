"""Score Coordinator predictions on the frozen test set with deterministic metrics.

Run a model and score it:
  score_coord.py run --base-url http://127.0.0.1:8080/v1 --model x --out preds/base4b.jsonl
  score_coord.py run --gemini gemini-4-neon --out preds/gemini.jsonl   (GEMINI_API_KEY from env)
Score any predictions file (ours, or platform teacher/student predictions):
  score_coord.py score preds/*.jsonl

Metrics, per row: exact (same calls, same args, free text ignored), tools (same set of tool names),
priority (update_case priority, or none on both sides), human_recall (request_human present when the
reference has it), rule_errors (check_rules.py hard rules).
"""
import json, sys, os, argparse, time, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).parent))
from check_rules import check

HERE = pathlib.Path(__file__).parent
FREE = {"reason", "text", "summary"}


def load_test():
    rows = []
    for l in open(HERE / "test.jsonl"):
        m = [x for x in json.loads(l)["messages"] if x["role"] != "system"]
        rows.append((m[0]["content"], m[1]))
    return rows


def calls_of(msg):
    out = []
    for t in (msg or {}).get("tool_calls") or []:
        f = t.get("function", t)
        a = f.get("arguments", {})
        if isinstance(a, str):
            try: a = json.loads(a)
            except Exception: a = {"_unparseable": a}
        if f["name"] == "update_case" and a.get("fields") == {}:
            a = {k: v for k, v in a.items() if k != "fields"}
        out.append({"name": f["name"], "arguments": a})
    return out


def norm(cs):
    return sorted((c["name"], json.dumps({k: v for k, v in c["arguments"].items() if k not in FREE}, sort_keys=True)) for c in cs)


def prio(cs):
    for c in cs:
        if c["name"] == "update_case": return c["arguments"].get("priority")
    return None


def score_rows(pairs):
    n = len(pairs); s = dict(exact=0, tools=0, priority=0, human_ref=0, human_hit=0, rule_err=0, parse_fail=0)
    for inp, ref, pred in pairs:
        R, P = calls_of(ref), calls_of(pred)
        if pred is None: s["parse_fail"] += 1
        s["exact"] += norm(R) == norm(P)
        s["tools"] += sorted(c["name"] for c in R) == sorted(c["name"] for c in P)
        s["priority"] += prio(R) == prio(P)
        if any(c["name"] == "request_human" for c in R):
            s["human_ref"] += 1; s["human_hit"] += any(c["name"] == "request_human" for c in P)
        try: s["rule_err"] += bool(check(json.loads(inp), P))
        except Exception: s["rule_err"] += 1
    return {"n": n, "exact": s["exact"] / n, "tools": s["tools"] / n, "priority": s["priority"] / n,
            "human_recall": s["human_hit"] / max(1, s["human_ref"]), "rule_error_rate": s["rule_err"] / n,
            "failed": s["parse_fail"]}


def load_preds(path):
    """Our preds ({input, prediction}) or platform predictions ({prompt, completion, prediction})."""
    test = {inp: ref for inp, ref in load_test()}; pairs = []
    for l in open(path):
        r = json.loads(l)
        if "prompt" in r:
            inp = [m for m in r["prompt"] if m["role"] == "user"][0]["content"]
        else:
            inp = r["input"]
        if inp in test: pairs.append((inp, test[inp], r.get("prediction")))
    return pairs


def run(args):
    sysprompt = json.load(open(HERE / "job_description.json"))["task_description"]
    tools = json.load(open(HERE / "job_description.json"))["tools"]
    if args.gemini:
        from openai import OpenAI
        cl = OpenAI(base_url="https://generativelanguage.googleapis.com/v1beta/openai/", api_key=os.environ["GEMINI_API_KEY"])
        model = args.gemini
    else:
        from openai import OpenAI
        cl = OpenAI(base_url=args.base_url, api_key="none"); model = args.model
    out = open(args.out, "w"); lat = []
    for inp, ref in load_test():
        t0 = time.time(); pred = None
        kw = dict(model=model, messages=[{"role": "system", "content": sysprompt}, {"role": "user", "content": inp}],
                  tools=tools, tool_choice="auto", temperature=0, max_tokens=600)
        if not args.gemini: kw["parallel_tool_calls"] = True
        else: kw["max_tokens"] = 4096  # Gemini thinking counts against max_tokens; 600 left empty answers
        for attempt in range(3):
            try:
                m = cl.chat.completions.create(**kw).choices[0].message
                pred = {"content": m.content, "tool_calls": [{"function": {"name": t.function.name, "arguments": t.function.arguments}} for t in (m.tool_calls or [])]}
                break
            except Exception as e:
                err = type(e).__name__; time.sleep(2 * (attempt + 1))
        lat.append(time.time() - t0)
        out.write(json.dumps({"input": inp, "prediction": pred}, ensure_ascii=False) + "\n"); out.flush()
    lat.sort(); print(f"done {len(lat)} rows, median latency {lat[len(lat)//2]:.2f}s, p90 {lat[int(len(lat)*.9)]:.2f}s")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(); sp = ap.add_subparsers(dest="cmd")
    r = sp.add_parser("run"); r.add_argument("--base-url", default="http://127.0.0.1:8080/v1"); r.add_argument("--model", default="local")
    r.add_argument("--gemini"); r.add_argument("--out", required=True)
    s = sp.add_parser("score"); s.add_argument("files", nargs="+")
    a = ap.parse_args()
    if a.cmd == "run": run(a)
    else:
        print(f"{'file':40} {'n':>4} {'exact':>6} {'tools':>6} {'prio':>6} {'human':>6} {'rules':>6}")
        for f in a.files:
            m = score_rows(load_preds(f))
            print(f"{pathlib.Path(f).stem[:40]:40} {m['n']:>4} {m['exact']:6.3f} {m['tools']:6.3f} {m['priority']:6.3f} {m['human_recall']:6.3f} {m['rule_error_rate']:6.3f}")
