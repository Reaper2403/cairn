"""Coordinator scoring harness (COMMAND §16).

  laptop/.venv/bin/python laptop/eval/score.py --model base    --set distil/coordinator/test.jsonl --gguf <base.gguf>
  laptop/.venv/bin/python laptop/eval/score.py --model student --set distil/coordinator/test.jsonl --gguf <student.gguf>
  laptop/.venv/bin/python laptop/eval/score.py --model gemini  --set distil/coordinator/test.jsonl      (needs GEMINI_API_KEY; network)
  laptop/.venv/bin/python laptop/eval/score.py --model teacher --teacher-score 0.87                   (number from the Distil platform eval)

--gguf starts llama-server (--jinja -np 2 -c 8192, thinking off) on :8080 for the run and stops it after; without --gguf an
already running llama-server is used. Each run updates laptop/eval/results.json and rewrites laptop/eval/results.md.
Metrics: tool-call equivalence (exact names + arguments per row, order-insensitive), priority accuracy, validator rejection rate.
"""
from __future__ import annotations

import argparse
import json
import os
import signal
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
os.environ.setdefault("CAIRN_NO_APP", "1")

import httpx  # noqa: E402

from cc import config  # noqa: E402
from cc.coordinator import TOOLS, parse_model_output, system_prompt  # noqa: E402
from cc.validator import normalize_call, validate  # noqa: E402

RESULTS_JSON = HERE / "results.json"
RESULTS_MD = HERE / "results.md"


def load_rows(path: Path) -> list[dict]:
    rows = []
    for line in path.read_text().splitlines():
        if not line.strip():
            continue
        r = json.loads(line)
        msgs = r["messages"]
        user = next(m for m in msgs if m["role"] == "user")
        asst = next((m for m in msgs if m["role"] == "assistant"), {})
        rows.append({"input": json.loads(user["content"]), "gold": [normalize_call(c) for c in asst.get("tool_calls") or []]})
    return rows


def canon(calls: list[dict]) -> list[str]:
    return sorted(json.dumps({"name": c["name"], "arguments": c["arguments"]}, sort_keys=True) for c in calls)


def effective_priority(inp: dict, calls: list[dict]) -> int:
    for c in calls:
        if c["name"] == "update_case" and isinstance(c["arguments"].get("priority"), int):
            return c["arguments"]["priority"]
    return inp["case"]["priority"]


def case_from_input(inp: dict, now: float) -> tuple[dict, list[dict], set[str]]:
    c = inp["case"]
    w = c.get("watch") or {}
    case = {"case_id": c["id"], "channel": c["channel"], "priority": c["priority"], "autopilot": c["autopilot"], "owner": c.get("owner"), "facts": c.get("facts") or {},
            "watch": {"interaction": {"lang": w.get("lang"), "sos_active": w.get("sos_active")}} if w else None,
            "open_question": {"qid": c["open_question"], "sent_ts": now} if c.get("open_question") else None,
            "q_times": [now - 1] * int(c.get("questions_10min") or 0), "last_phrase_ts": 0,
            "quiet_until_ts": now + 60 if c.get("quiet") else 0}
    teams = [{"team_id": t["id"], "status": t.get("status")} for t in inp.get("teams", [])]
    ev = inp.get("event") if isinstance(inp.get("event"), dict) else {}
    det = ev.get("detail") if isinstance(ev.get("detail"), dict) else {}
    facts = c.get("facts") if isinstance(c.get("facts"), dict) else {}
    ids = {c["id"]} | set(det.get("near_watches") or []) | set(facts.get("near_watches") or [])
    return case, teams, ids


def predict_llama(inp: dict, client: httpx.Client, prompt: str) -> list[dict]:
    body = {"model": "coordinator", "messages": [{"role": "system", "content": prompt}, {"role": "user", "content": json.dumps(inp, separators=(",", ":"))}],
            "tools": TOOLS, "tool_choice": "auto", "parallel_tool_calls": True, "temperature": 0, "max_tokens": 400}
    r = client.post(f"{config.LLAMA_URL}/v1/chat/completions", json=body)
    r.raise_for_status()
    return parse_model_output(r.json()["choices"][0]["message"])


def start_llama(gguf: str) -> subprocess.Popen:
    port = config.LLAMA_URL.rsplit(":", 1)[-1]
    p = subprocess.Popen(["llama-server", "-m", gguf, "--port", port, "--jinja", "-np", "2", "-c", "8192",
                          "--chat-template-kwargs", '{"enable_thinking": false}', "-a", "coordinator"],
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    for _ in range(240):
        try:
            if httpx.get(f"{config.LLAMA_URL}/health", timeout=1).status_code == 200:
                return p
        except Exception:
            pass
        time.sleep(0.5)
    p.kill()
    raise SystemExit("llama-server did not become healthy")


def score(kind: str, rows: list[dict], label: str) -> dict:
    prompt = system_prompt()[0]
    client = httpx.Client(timeout=60)
    n = eq = pri = rej_calls = all_calls = errors = 0
    lat = []
    for r in rows:
        n += 1
        t0 = time.time()
        try:
            if kind == "gemini":
                from cc.globalsvc import gemini_calls
                calls = [normalize_call(c) for c in gemini_calls(r["input"], prompt)]
            else:
                calls = predict_llama(r["input"], client, prompt)
        except Exception as e:
            errors += 1
            print(f"row {n}: error {type(e).__name__}: {str(e)[:100]}", file=sys.stderr)
            calls = []
        lat.append(time.time() - t0)
        eq += canon(calls) == canon(r["gold"])
        pri += effective_priority(r["input"], calls) == effective_priority(r["input"], r["gold"])
        now = time.time()
        case, teams, ids = case_from_input(r["input"], now)
        v = validate(calls, case, teams, ids, now=now)
        all_calls += len(v)
        rej_calls += sum(1 for x in v if x["verdict"] != "ok")
    return {"model": kind, "label": label, "rows": n, "tool_call_equivalence": round(eq / n, 3) if n else None,
            "priority_accuracy": round(pri / n, 3) if n else None,
            "validator_rejection_rate": round(rej_calls / all_calls, 3) if all_calls else 0.0,
            "errors": errors, "mean_latency_s": round(sum(lat) / len(lat), 2) if lat else None, "ts": int(time.time())}


def write(result: dict, test_set: str):
    data = json.loads(RESULTS_JSON.read_text()) if RESULTS_JSON.exists() else {}
    data[result["model"]] = {**result, "set": test_set}
    RESULTS_JSON.write_text(json.dumps(data, indent=1))
    order = ["base", "student", "teacher", "gemini"]
    lines = ["# Coordinator scores (COMMAND §16)", "", "Generated by `laptop/eval/score.py`. Teacher row: number copied from the Distil platform evaluation.", "",
             "| Model | What | Test set | Rows | Tool-call equivalence | Priority accuracy | Validator rejection rate | Mean latency |",
             "|---|---|---|---|---|---|---|---|"]
    for k in order:
        d = data.get(k)
        if not d:
            lines.append(f"| {k} | not run yet | | | | | | |")
            continue
        f = lambda x: "–" if x is None else x
        lines.append(f"| {k} | {d.get('label', '')} | {d.get('set', '')} | {f(d.get('rows'))} | {f(d.get('tool_call_equivalence'))} | "
                     f"{f(d.get('priority_accuracy'))} | {f(d.get('validator_rejection_rate'))} | {f(d.get('mean_latency_s'))} |")
    RESULTS_MD.write_text("\n".join(lines) + "\n")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", required=True, choices=["base", "student", "teacher", "gemini"])
    ap.add_argument("--set", default=str(config.LAPTOP_DIR.parent / "distil" / "coordinator" / "test.jsonl"))
    ap.add_argument("--gguf")
    ap.add_argument("--teacher-score", type=float, help="tool_call_equivalence reported by the Distil platform")
    ap.add_argument("--limit", type=int)
    a = ap.parse_args()
    config.load_env()
    if a.model == "teacher":
        if a.teacher_score is None:
            raise SystemExit("--teacher-score is required (copy it from the Distil platform evaluation)")
        res = {"model": "teacher", "label": "Distil platform eval (copied)", "rows": None, "tool_call_equivalence": a.teacher_score,
               "priority_accuracy": None, "validator_rejection_rate": None, "mean_latency_s": None, "ts": int(time.time())}
        write(res, "platform")
        print(json.dumps(res))
        return
    rows = load_rows(Path(a.set))[: a.limit]
    if not rows:
        raise SystemExit(f"no rows in {a.set}")
    proc = start_llama(a.gguf) if a.gguf and a.model in ("base", "student") else None
    try:
        label = Path(a.gguf).name if a.gguf else (os.environ.get("GEMINI_MODEL", "gemini") if a.model == "gemini" else "running llama-server")
        res = score(a.model, rows, label)
    finally:
        if proc:
            proc.send_signal(signal.SIGTERM)
            proc.wait(10)
    write(res, Path(a.set).name)
    print(json.dumps(res))


if __name__ == "__main__":
    main()
