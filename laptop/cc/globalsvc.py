"""Global services (COMMAND §14): run only while the dashboard uplink switch is on. Keys from env only, never logged."""
from __future__ import annotations

import asyncio
import json
import os
import re
import time

from . import config
from .store import new_id

CLOUD_DDL = ("CREATE TABLE IF NOT EXISTS events (site String, event_id String, ts DateTime64(3), node String, case_id String, kind String, "
             "payload String, source String, model_version String, version UInt64) ENGINE = ReplacingMergeTree(version) ORDER BY (site, event_id)")
COLS = ["site", "event_id", "ts", "node", "case_id", "kind", "payload", "source", "model_version", "version"]


class GlobalSvc:
    def __init__(self, hub):
        self.hub = hub
        self.uplink = bool(hub.store.kv_get("uplink", False))
        self.last_sync_ts = hub.store.kv_get("last_sync_ts")
        self.synced_total = int(hub.store.kv_get("synced_total", 0))
        self.last_error = None
        self.last_tavily_ts = 0.0
        self.gemini_enabled = True
        self.gemini_q: list[tuple[float, dict, dict]] = []
        self.gemini_last = 0.0
        self.gemini_flags = 0
        self._wake = asyncio.Event()
        self._ch = None
        self._gemini_busy = False

    def status(self) -> dict:
        return {"uplink": self.uplink, "last_sync_ts": self.last_sync_ts, "synced_total": self.synced_total,
                "last_synced_version": self.hub.store.kv_get("last_synced_version", 0), "error": self.last_error,
                "gemini_enabled": self.gemini_enabled, "gemini_flags": self.gemini_flags, "gemini_queue": len(self.gemini_q)}

    def set_uplink(self, on: bool):
        self.uplink = on
        self.hub.store.kv_set("uplink", on)
        self.hub.note(f"uplink {'ON' if on else 'OFF'}")
        if on:
            self.last_tavily_ts = 0
            self._wake.set()

    async def run(self):
        last_sync = 0.0
        while True:
            try:
                await asyncio.wait_for(self._wake.wait(), timeout=1)
            except asyncio.TimeoutError:
                pass
            woke = self._wake.is_set()
            self._wake.clear()
            if not self.uplink:
                continue
            now = time.time()
            try:
                if woke or now - last_sync >= config.SYNC_EVERY_S:
                    last_sync = now
                    await self.sync_once()
                if now - self.last_tavily_ts >= config.TAVILY_EVERY_S:
                    self.last_tavily_ts = now
                    await self.tavily_once()
                if self.gemini_q and not self._gemini_busy:
                    self._gemini_busy = True
                    t = asyncio.create_task(self.gemini_step())
                    t.add_done_callback(lambda _: setattr(self, "_gemini_busy", False))
            except Exception as e:
                self.last_error = f"{type(e).__name__}: {str(e)[:120]}"
                self.hub.note(f"global service error: {self.last_error}")

    # ---- §14.1 ClickHouse Cloud sync -----------------------------------------------------------------------------
    def _client(self):
        if self._ch is None:
            import clickhouse_connect
            self._ch = clickhouse_connect.get_client(host=os.environ["CLICKHOUSE_HOST"], port=int(os.environ.get("CLICKHOUSE_PORT", "8443")),
                                                     username=os.environ.get("CLICKHOUSE_USER", "default"),
                                                     password=os.environ.get("CLICKHOUSE_PASSWORD", ""), secure=True)
            self._ch.command(CLOUD_DDL)
        return self._ch

    async def sync_once(self) -> int:
        if not self.uplink:
            return 0
        last = int(self.hub.store.kv_get("last_synced_version", 0))
        rows = await asyncio.to_thread(self.hub.log.query,
                                       f"SELECT event_id, toUnixTimestamp64Milli(ts) AS ts_ms, node, case_id, kind, payload, source, model_version, version "
                                       f"FROM events WHERE version > {last} ORDER BY version LIMIT 50000")
        if not rows:
            self.last_sync_ts = int(time.time())
            self.hub.store.kv_set("last_sync_ts", self.last_sync_ts)
            return 0
        from datetime import datetime, timezone
        data = [[config.SITE, r["event_id"], datetime.fromtimestamp(int(r["ts_ms"]) / 1000, tz=timezone.utc), r["node"], r["case_id"], r["kind"],
                 r["payload"], r["source"], r["model_version"], int(r["version"])] for r in rows]

        def push():
            self._client().insert("events", data, column_names=COLS)
        await asyncio.to_thread(push)
        top = max(int(r["version"]) for r in rows)
        self.hub.store.kv_set("last_synced_version", top)
        self.synced_total += len(rows)
        self.hub.store.kv_set("synced_total", self.synced_total)
        self.last_sync_ts = int(time.time())
        self.hub.store.kv_set("last_sync_ts", self.last_sync_ts)
        self.last_error = None
        self.hub.log.log("sync", {"rows": len(rows), "to_version": top}, source="cc")
        self.hub.dash_dirty()
        return len(rows)

    async def cloud_count(self) -> dict:
        def q():
            c = self._client()
            final = c.query(f"SELECT count() FROM events FINAL WHERE site = '{config.SITE}'").result_rows[0][0]
            raw = c.query(f"SELECT count() FROM events WHERE site = '{config.SITE}'").result_rows[0][0]
            return {"final": final, "raw": raw}
        return await asyncio.to_thread(q)

    # ---- §14.2 Tavily official updates ---------------------------------------------------------------------------
    async def tavily_once(self) -> int:
        if not self.uplink or not os.environ.get("TAVILY_API_KEY"):
            return 0
        from tavily import TavilyClient
        client = TavilyClient(api_key=os.environ["TAVILY_API_KEY"])
        area = config.AREA
        n = 0
        known = {u.get("source_url") for u in self.hub.store.all("official_update")}
        for q in (f"Hochwasser Warnung {area}", f"Notunterkunft {area}", f"flood warning {area}"):
            res = await asyncio.to_thread(client.search, q, include_domains=config.TAVILY_DOMAINS, max_results=5)
            for r in res.get("results", []):
                if r.get("url") in known:
                    continue
                known.add(r.get("url"))
                self.hub.store.put("official_update", {"update_id": new_id("u-"), "text": shorten(r.get("title", ""), r.get("content", "")),
                                                       "source_url": r.get("url"), "fetched_ts": int(time.time()), "status": "pending",
                                                       "expires_ts": None, "query": q})
                n += 1
        self.hub.note(f"Tavily: {n} new official updates pending approval")
        self.hub.dash_dirty()
        return n

    def approve_update(self, update_id: str, ok: bool, by: str = "operator"):
        u = self.hub.store.get("official_update", update_id)
        if not u or u["status"] != "pending":
            return
        u["status"] = "approved" if ok else "rejected"
        if ok:
            u["expires_ts"] = int(time.time() + config.UPDATE_TTL_S)
            dom = re.sub(r"^https?://(www\.)?", "", u.get("source_url") or "").split("/")[0]
            payload = {"update_id": u["update_id"], "kind": "OFFICIAL", "text": u["text"], "source": dom, "approved_by": by, "expires_ts": u["expires_ts"]}
            nodes = set(self.hub.outboxes) | set(self.hub.links)
            for node in nodes:
                self.hub.send_down(node, "update", payload)
            for id4 in list(self.hub.virtual):
                self.hub.send_virtual(id4, f"SHOW,OFFICIAL,{u['text']}")
        self.hub.store.put("official_update", u)
        self.hub.log.log("update", u)

    # ---- §14.3 Gemini second opinion -----------------------------------------------------------------------------
    def maybe_second_opinion(self, d: dict, case: dict):
        if not (self.uplink and self.gemini_enabled and d["source"] == "model" and os.environ.get("GEMINI_API_KEY")):
            return
        p1 = case.get("priority") == 1
        brief = any(c["name"] == "brief_team" for c in d["calls"])
        if p1 or brief:
            self.gemini_q.append((time.time(), d, case))
            self._wake.set()

    async def gemini_step(self):
        now = time.time()
        self.gemini_q = [x for x in self.gemini_q if now - x[0] <= config.GEMINI_MAX_AGE_S]
        if not self.gemini_q or now - self.gemini_last < config.GEMINI_MIN_GAP_S:
            return
        _, d, case = self.gemini_q.pop(0)
        self.gemini_last = now
        try:
            calls = await asyncio.to_thread(gemini_calls, d["input"])
        except Exception as e:
            self.gemini_enabled = False
            self.hub.note(f"Gemini unavailable, second opinion disabled: {type(e).__name__}")
            return
        self.hub.log.log("decision", {"decision_id": d["decision_id"], "calls": calls}, case_id=case["case_id"], source="gemini",
                         model_version=os.environ.get("GEMINI_MODEL", ""))
        diff = compare(d["calls"], calls)
        c = self.hub.store.case(case["case_id"])
        if c is not None:
            c["gemini_flag"] = ({"text": "Gemini suggests: " + summarize(calls), "decision_id": d["decision_id"], "ts": int(now)} if diff else None)
            if diff:
                self.gemini_flags += 1
            self.hub.store.save_case(c)
            self.hub.dash_dirty()


def shorten(title: str, content: str, n: int = 140) -> str:
    first = re.split(r"(?<=[.!?])\s", (content or "").strip(), maxsplit=1)[0]
    text = re.sub(r"\s+", " ", f"{title.strip()}: {first}" if first else title.strip())
    return text if len(text) <= n else text[: n - 1].rstrip() + "…"


def summarize(calls: list[dict]) -> str:
    out = []
    for c in calls:
        a = c.get("arguments") or {}
        out.append(f"{c['name']}(P{a['priority']})" if "priority" in a else c["name"])
    return ", ".join(out) or "no action"


def compare(ours: list[dict], theirs: list[dict]) -> bool:
    """True on disagreement: different tool names or different priorities."""
    pn = lambda cs: {c["name"] for c in cs}
    pr = lambda cs: sorted((c["name"], (c.get("arguments") or {}).get("priority")) for c in cs if "priority" in (c.get("arguments") or {}))
    return pn(ours) != pn(theirs) or pr(ours) != pr(theirs)


def to_genai_schema(s: dict) -> dict:
    """OpenAI JSON schema → GenAI Schema dict (drop unsupported keys)."""
    out = {}
    for k, v in s.items():
        if k in ("additionalProperties",):
            continue
        if k == "properties":
            out[k] = {pk: to_genai_schema(pv) for pk, pv in v.items()}
        elif k == "items":
            out[k] = to_genai_schema(v)
        elif k in ("minimum", "maximum"):
            out[k] = v
        else:
            out[k] = v
    return out


def _ints(v):
    """GenAI returns numbers as floats; tools.json wants integers."""
    if isinstance(v, float) and v.is_integer():
        return int(v)
    if isinstance(v, dict):
        return {k: _ints(x) for k, x in v.items()}
    if isinstance(v, list):
        return [_ints(x) for x in v]
    return v


def gemini_calls(model_input: dict, system: str | None = None) -> list[dict]:
    from google import genai
    from google.genai import types

    from .coordinator import TOOLS, system_prompt
    client = genai.Client(api_key=os.environ["GEMINI_API_KEY"])
    decls = [types.FunctionDeclaration(name=t["function"]["name"], description=t["function"]["description"],
                                       parameters=to_genai_schema(t["function"]["parameters"])) for t in TOOLS]
    cfg = types.GenerateContentConfig(system_instruction=system or system_prompt()[0], temperature=0,
                                      tools=[types.Tool(function_declarations=decls)],
                                      automatic_function_calling=types.AutomaticFunctionCallingConfig(disable=True))
    r = client.models.generate_content(model=os.environ.get("GEMINI_MODEL", "gemini-4-neon"), contents=json.dumps(model_input), config=cfg)
    calls = []
    for cand in r.candidates or []:
        for part in (cand.content.parts if cand.content else []) or []:
            if part.function_call:
                calls.append({"name": part.function_call.name, "arguments": _ints(dict(part.function_call.args or {}))})
        break
    return calls
