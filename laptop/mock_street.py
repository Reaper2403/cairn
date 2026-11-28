"""Fake rescuer phone for command-centre tests (COMMAND C1). Speaks cairn.street.v1 (PHONE §5) and replays a JSON script.

Usage:  laptop/.venv/bin/python laptop/mock_street.py --script laptop/cc/scenarios/street_replay.json [--url ws://127.0.0.1:8001] [--node P1]
Script: JSON array of steps:
  {"type":"snapshot","payload":{...}}        send an up message (hello is sent automatically first)
  {"wait_s":2}                                pause
  {"dup":true}                                re-send the previous message with the same id (dedup check)
  {"accept_tasks":true}                       auto task_ack accepted for every task received
  {"tool_results":"done"}                     reply tool_result done|failed per received tool_calls call
"""
from __future__ import annotations

import argparse
import asyncio
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import websockets  # noqa: E402

from cc.protocol import CaseView, envelope  # noqa: E402


class MockPhone:
    def __init__(self, url: str = "ws://127.0.0.1:8001", node: str = "P1", verbose: bool = True):
        self.url, self.node, self.verbose = url.rstrip("/"), node, verbose
        self.ws = None
        self.seq = 0
        self.sent: dict[str, dict] = {}
        self.acked: set[str] = set()
        self.received: list[dict] = []
        self.accept_tasks = False
        self.tool_results = None
        self.reader = None
        self.last = None

    async def connect(self, hello: bool = True):
        self.ws = await websockets.connect(f"{self.url}/ws/street/{self.node}")
        self.seq = 0
        self.reader = asyncio.create_task(self._read())
        if hello:
            await self.send("hello", {"app": "cairn-street-mock", "version": "0.1.0", "outbox": 0})

    async def close(self):
        if self.reader:
            self.reader.cancel()
        if self.ws:
            await self.ws.close()

    async def send(self, type_: str, payload: dict, id_: str | None = None, seq: int | None = None) -> dict:
        if seq is None:
            self.seq += 1
            seq = self.seq
        env = envelope(type_, self.node, payload, id_=id_, seq=seq)
        self.sent[env["id"]] = env
        self.last = env
        await self.ws.send(json.dumps(env))
        return env

    async def resend(self, env: dict):
        self.seq += 1
        await self.ws.send(json.dumps({**env, "seq": self.seq}))

    async def _read(self):
        async for txt in self.ws:
            m = json.loads(txt)
            if m["type"] == "ack":
                self.acked.add(m["payload"]["id"])
                continue
            self.received.append(m)
            self.seq += 1
            await self.ws.send(json.dumps(envelope("ack", self.node, {"id": m["id"]}, seq=self.seq)))
            if self.verbose:
                print("<-", m["type"], json.dumps(m["payload"])[:160])
            if m["type"] == "case_view":
                CaseView.model_validate(m["payload"])
            if m["type"] == "task" and self.accept_tasks:
                await self.send("task_ack", {"task_id": m["payload"]["task_id"], "status": "accepted", "note": "mock"})
            if m["type"] == "tool_calls" and self.tool_results:
                for i, _ in enumerate(m["payload"]["calls"]):
                    await self.send("tool_result", {"in_reply_to": m["id"], "call_index": i, "status": self.tool_results,
                                                    "detail": "no_link" if self.tool_results == "failed" else ""})

    def of_type(self, t: str) -> list[dict]:
        return [m for m in self.received if m["type"] == t]

    async def wait_for(self, pred, timeout: float = 5.0):
        t = 0.0
        while t < timeout:
            for m in self.received:
                if pred(m):
                    return m
            await asyncio.sleep(0.05)
            t += 0.05
        raise TimeoutError("message not received")

    async def run_script(self, steps: list[dict]):
        for s in steps:
            if "wait_s" in s:
                await asyncio.sleep(s["wait_s"])
            elif s.get("dup") and self.last:
                await self.resend(self.last)
            elif "accept_tasks" in s:
                self.accept_tasks = bool(s["accept_tasks"])
            elif "tool_results" in s:
                self.tool_results = s["tool_results"]
            elif "type" in s:
                env = await self.send(s["type"], s.get("payload", {}))
                if self.verbose:
                    print("->", s["type"], env["id"][:8])


async def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", default="ws://127.0.0.1:8001")
    ap.add_argument("--node", default="P1")
    ap.add_argument("--script", required=True)
    ap.add_argument("--linger", type=float, default=5)
    a = ap.parse_args()
    ph = MockPhone(a.url, a.node)
    await ph.connect()
    await ph.run_script(json.loads(Path(a.script).read_text()))
    await asyncio.sleep(a.linger)
    unacked = [i for i in ph.sent if i not in ph.acked]
    print(f"sent {len(ph.sent)}, acked {len(ph.sent) - len(unacked)}, received {len(ph.received)} "
          f"({', '.join(sorted({m['type'] for m in ph.received}))})")
    await ph.close()
    sys.exit(1 if unacked else 0)


if __name__ == "__main__":
    asyncio.run(main())
