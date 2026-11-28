"""Coordinator runner (COMMAND §7): per-case serialised, 2 slots across cases, model via llama-server, rule fallback."""
from __future__ import annotations

import asyncio
import json
import re
import time

import httpx

from . import config
from .executor import execute
from .rules import rule_calls, watch_state
from .store import new_id
from .validator import normalize_call, validate

TOOLS = json.loads(config.TOOLS_PATH.read_text())


def system_prompt() -> tuple[str, str]:
    try:
        d = json.loads(config.DISTIL_JOB_PATH.read_text())
        if d.get("task_description"):
            return d["task_description"], "distil/job_description.json"
    except Exception:
        pass
    return config.PROMPT_V0_PATH.read_text(), "coordinator_v0.txt"


def build_input(event: dict, case: dict, teams: list[dict], all_cases: list[dict], now: float | None = None) -> dict:
    """§7.1 model input (+ owner/state, as the Distil dataset uses)."""
    now = time.time() if now is None else now
    w = watch_state(case)
    contact = case.get("last_answer_ts") or case.get("created_ts") or now
    watch = {k: w[k] for k in ("mode", "body_state", "hr_bpm", "hr_trend", "still_min", "sos_active", "needs_attention", "proximity", "battery", "lang")}
    oq = case.get("open_question")
    return {
        "event": event,
        "case": {"id": case["case_id"], "channel": case.get("channel"), "priority": case.get("priority") or 3,
                 "needs_human": bool(case.get("needs_human")), "autopilot": bool(case.get("autopilot", True)),
                 "owner": case.get("owner"), "state": case.get("state"),
                 "watch": watch if case.get("channel") != "report" else None,
                 "facts": {k: v for k, v in (case.get("facts") or {}).items() if k != "transcript"},
                 "history": [h[:80] for h in (case.get("history") or [])[-6:]],
                 "open_question": oq["qid"] if oq else None,
                 "questions_10min": len([t for t in case.get("q_times") or [] if now - t < 600]),
                 "missed_checkins": case.get("missed_checkins") or 0,
                 "minutes_since_contact": int((now - contact) // 60),
                 "quiet": now < (case.get("quiet_until_ts") or 0)},
        "teams": [{"id": str(t["team_id"]), "status": t.get("status"), "near": bool(case.get("node") and t.get("node") == case.get("node")),
                   **({"simulated": True} if t.get("simulated") else {})} for t in teams],
        "others": {"open_p1": sum(1 for c in all_cases if c.get("priority") == 1 and c.get("state") != "closed" and c["case_id"] != case["case_id"]),
                   "cases_total": sum(1 for c in all_cases if c.get("state") != "closed")},
    }


def parse_model_output(msg: dict) -> list[dict]:
    """OpenAI message → calls. Handles native tool_calls, plain NO_ACTION, and <tool_call>{json}</tool_call> text."""
    calls = [normalize_call(tc) for tc in (msg.get("tool_calls") or [])]
    if calls:
        return calls
    text = (msg.get("content") or "").strip()
    if not text or text == "NO_ACTION":
        return []
    found = re.findall(r"<tool_call>\s*(\{.*?\})\s*</tool_call>", text, re.S)
    if not found:
        raise ValueError("unparsable model output")
    return [normalize_call(json.loads(f)) for f in found]


class Coordinator:
    def __init__(self, hub):
        self.hub = hub
        self.pending: dict[str, dict] = {}
        self.running: set[str] = set()
        self.thinking: dict[str, float] = {}  # case_id -> model call start (dashboard: "local model thinking…")
        self.slots = asyncio.Semaphore(config.LLAMA_SLOTS)
        self.client = httpx.AsyncClient(timeout=config.MODEL_TIMEOUT_S)
        self.model_version = None
        self.model_ok = None  # None unknown, True/False after last attempt
        self.use_model = True
        self.prompt, self.prompt_source = system_prompt()
        self.tasks: set[asyncio.Task] = set()

    # ---- queueing -------------------------------------------------------------------------------------------------
    def enqueue(self, case_id: str, event: dict):
        old = self.pending.get(case_id)
        if old and old.get("type") == "snapshot_change" and event.get("type") == "snapshot_change":
            od, nd = old["detail"], event["detail"]
            event = {"type": "snapshot_change", "detail": {"changed": sorted(set(od["changed"]) | set(nd["changed"])),
                                                           "from": {**nd["from"], **od["from"]}, "to": {**od["to"], **nd["to"]}}}
        self.pending[case_id] = event
        if case_id not in self.running:
            self.running.add(case_id)
            t = asyncio.get_event_loop().create_task(self._worker(case_id))
            self.tasks.add(t)
            t.add_done_callback(self.tasks.discard)

    async def _worker(self, case_id: str):
        try:
            while case_id in self.pending:
                ev = self.pending.pop(case_id)
                try:
                    async with self.slots:
                        await self.run_once(case_id, ev)
                except Exception as e:  # never kill the worker
                    self.hub.note(f"coordinator error {case_id}: {e!r}")
        finally:
            self.running.discard(case_id)

    async def idle(self, timeout: float = 10):
        t0 = time.time()
        while (self.pending or self.running) and time.time() - t0 < timeout:
            await asyncio.sleep(0.02)

    # ---- one decision ---------------------------------------------------------------------------------------------
    async def run_once(self, case_id: str, event: dict):
        hub = self.hub
        case = hub.store.case(case_id)
        if not case or case.get("state") == "closed":
            return
        case["last_event"] = event
        teams = hub.store.all("team")
        inp = build_input(event, case, teams, hub.store.cases())
        t0 = time.time()
        source, raw, calls, fallback_reason = "model", None, None, None
        if self.use_model:
            try:
                self.thinking[case_id] = t0
                hub.dash_dirty()
                try:
                    raw, calls = await self.call_model(inp)
                finally:
                    self.thinking.pop(case_id, None)
                self.model_ok = True
            except Exception as e:
                self.model_ok = False
                fallback_reason = type(e).__name__ + (f": {e}" if str(e) else "")
        else:
            fallback_reason = "model disabled"
        case_ids = {c["case_id"] for c in hub.store.cases()}
        verdicts, model_rejected = None, []
        if calls is not None:
            verdicts = validate(calls, case, teams, case_ids)
            model_rejected = [{"name": v["call"]["name"], "args": v["call"].get("arguments"), "verdict": v["verdict"]} for v in verdicts if v["verdict"] != "ok"]
            if verdicts and all(v["verdict"] != "ok" for v in verdicts):
                fallback_reason = "all calls rejected"
                calls = None
        if calls is not None and event.get("type") == "released" and not any(
                v["call"]["name"] == "resume_autopilot" and v["verdict"] == "ok" for v in verdicts):
            # safety net: "Give back to AI" must not depend on the model choosing resume_autopilot
            calls = calls + [c for c in rule_calls(event, case, teams) if c["name"] == "resume_autopilot"]
            verdicts = validate(calls, case, teams, case_ids)
            fallback_reason = "safety rule added resume_autopilot"
        if calls is None:
            source = "rule"
            calls = rule_calls(event, case, teams)
            verdicts = validate(calls, case, teams, case_ids)
        latency = int((time.time() - t0) * 1000)
        decision = {"decision_id": new_id("d-"), "case_id": case_id, "event": event, "input": inp, "raw_output": raw,
                    "calls": [v["call"] for v in verdicts], "source": source,
                    "model_version": self.model_version if source == "model" else "rule-v1", "latency_ms": latency,
                    "validator": [{"name": v["call"]["name"], "verdict": v["verdict"], "autonomy": v["autonomy"]} for v in verdicts],
                    "executed": [], "out_msg_id": None, "ts": int(time.time()), "fallback_reason": fallback_reason,
                    "model_rejected": model_rejected if source == "rule" else []}
        decision["executed"] = execute(hub, decision, case, verdicts)
        hub.store.put("decision", decision)
        hub.log.log("decision", decision, case_id=case_id, node=case.get("node") or "", source=source, model_version=decision["model_version"])
        hub.on_decision(decision, case)

    async def call_model(self, inp: dict) -> tuple[str, list[dict]]:
        body = {"model": "coordinator", "messages": [{"role": "system", "content": self.prompt},
                                                     {"role": "user", "content": json.dumps(inp, separators=(",", ":"))}],
                "tools": TOOLS, "tool_choice": "auto", "parallel_tool_calls": True, "temperature": 0, "max_tokens": 256}
        r = await asyncio.wait_for(self.client.post(f"{config.LLAMA_URL}/v1/chat/completions", json=body), config.MODEL_TIMEOUT_S)
        r.raise_for_status()
        d = r.json()
        if not self.model_version:
            await self.refresh_model_version()
        msg = d["choices"][0]["message"]
        return json.dumps(msg), parse_model_output(msg)

    async def warm(self):
        """One dummy call at startup so the cold first call (~45 s on the 2B) never lands in a demo decision."""
        if not self.use_model:
            return
        try:
            body = {"model": "coordinator", "messages": [{"role": "system", "content": self.prompt}, {"role": "user", "content": "{}"}],
                    "tools": TOOLS, "max_tokens": 8, "temperature": 0}
            await self.client.post(f"{config.LLAMA_URL}/v1/chat/completions", json=body, timeout=120)
            self.model_ok = True
        except Exception as e:
            self.hub.note(f"model warm-up failed: {e!r}")

    async def model_loop(self, every_s: float = 10):
        """Keep model_version current when llama-server is swapped to another GGUF (dashboard label follows /props)."""
        await self.warm()
        while True:
            await asyncio.sleep(every_s)
            await self.refresh_model_version()

    async def refresh_model_version(self):
        """model_version = the GGUF file name (COMMAND §7.3), from llama-server /props."""
        try:
            r = await self.client.get(f"{config.LLAMA_URL}/props", timeout=2)
            path = r.json().get("model_path")
            if path:
                self.model_version = path.rsplit("/", 1)[-1]
                return True
        except Exception:
            pass
        try:
            r = await self.client.get(f"{config.LLAMA_URL}/v1/models", timeout=2)
            data = r.json().get("data") or []
            if data:
                self.model_version = data[0].get("id", "").split("/")[-1]
            return True
        except Exception:
            return False


def model_display(version: str | None, ok: bool = True) -> str:
    """Honest display name for what llama-server actually has loaded (dashboard hero)."""
    if not ok or not version:
        return "Standard rules (safe)"
    v = version.lower()
    m = re.search(r"(\d+(?:\.\d+)?)b", v)
    size = (m.group(1) + "B") if m else ""
    if re.search(r"cairn|coord|distil|ft|tuned|lora|student", v):
        return f"CAIRN Coordinator {size} (distilled)".replace("  ", " ")
    base = re.sub(r"(-q\d.*|-f16.*|-bf16.*)?\.gguf$", "", version, flags=re.I)
    return f"Base {base} (untrained · test only)"
