#!/usr/bin/env python3
"""Tiny fake command centre for the CAIRN phone app (PHONE.md §5, task S7).

    python3 -m venv .venv && .venv/bin/pip install websockets
    .venv/bin/python laptop/mock_cc.py [--port 8001] [--drop-every 3] [--script laptop/fixtures/mock_cc/demo.json]

- Accepts ws://<host>:8001/ws/street/<node>.
- Acks every non-ack message (envelope + per-connection seq), except every Nth ack when
  --drop-every N is set, so the phone must resend; resends are de-duplicated by id and reported.
- Checks the phone's seq order per connection and prints gaps.
- Replies hello_ack {"time": now} to hello.
- --script pushes case_view / tool_calls / task / update messages at given seconds after connect:
  [{"after_s": 5, "type": "task", "payload": {...}}, ...]. Unacked down messages are resent every 3 s.
- Type a line on stdin while running: `task <text>`, `update <text>`, `view <id4> <prio> <reason>`, `ask <id4> <QID>`.
"""
import argparse, asyncio, json, sys, time, uuid

try:
    import websockets
except ImportError:
    sys.exit("pip install websockets")

seen_ids: set[str] = set()
counts: dict[str, int] = {}
dups = 0
conns: dict[str, "Conn"] = {}


class Conn:
    def __init__(self, ws, node):
        self.ws, self.node = ws, node
        self.seq = 0
        self.expect = None
        self.unacked: dict[str, tuple[float, dict]] = {}
        self.ack_n = 0

    def env(self, typ, payload, mid=None):
        self.seq += 1
        return {"schema": "cairn.street.v1", "type": typ, "id": mid or str(uuid.uuid4()),
                "ts": int(time.time() * 1000), "node": "CC", "seq": self.seq, "payload": payload}

    async def push(self, typ, payload):
        e = self.env(typ, payload)
        self.unacked[e["id"]] = (time.time(), e)
        await self.ws.send(json.dumps(e))
        print(f"  >> {typ} {json.dumps(payload)[:120]}")

    async def resend_loop(self):
        while True:
            await asyncio.sleep(1)
            now = time.time()
            for mid, (t, e) in list(self.unacked.items()):
                if now - t >= 3:
                    self.seq += 1
                    e = dict(e, seq=self.seq)
                    self.unacked[mid] = (now, e)
                    await self.ws.send(json.dumps(e))
                    print(f"  >> resend {e['type']} {mid[:8]}")


async def handler(ws, args, script):
    global dups
    path = ws.request.path if hasattr(ws, "request") else ws.path
    if "/ws/street/" not in path:
        await ws.close(1008, "mock_cc only serves /ws/street/<node>")
        return
    node = path.rstrip("/").split("/")[-1]
    c = Conn(ws, node)
    conns[node] = c
    print(f"[connect] {node} from {ws.remote_address}")
    tasks = [asyncio.create_task(c.resend_loop())]
    if script:
        async def run_script():
            for step in script:
                await asyncio.sleep(step.get("after_s", 0))
                await c.push(step["type"], step["payload"])
        tasks.append(asyncio.create_task(run_script()))
    try:
        async for raw in ws:
            m = json.loads(raw)
            typ, mid, seq = m.get("type"), m.get("id"), m.get("seq")
            if m.get("schema") != "cairn.street.v1":
                print("  !! bad schema", raw[:100]); continue
            if typ == "ack":
                c.unacked.pop(m["payload"].get("id"), None); continue
            if typ == "hello":
                c.expect = None
            if seq is not None:
                if c.expect is not None and seq != c.expect:
                    print(f"  !! seq gap: expected {c.expect} got {seq}")
                c.expect = seq + 1
            dup = mid in seen_ids
            seen_ids.add(mid)
            if dup:
                dups += 1
            else:
                counts[typ] = counts.get(typ, 0) + 1
            p = m.get("payload", {})
            short = p.get("line") or p.get("transcript") or json.dumps(p)[:100]
            print(f"<< {typ:13} seq={seq} {'DUP ' if dup else ''}{short}")
            c.ack_n += 1
            if args.drop_every and c.ack_n % args.drop_every == 0:
                print(f"  (dropping ack for {mid[:8]})")
            else:
                await ws.send(json.dumps(c.env("ack", {"id": mid})))
            if typ == "hello" and not dup:
                await c.push("hello_ack", {"time": int(time.time())})
    except websockets.ConnectionClosed:
        pass
    finally:
        for t in tasks: t.cancel()
        conns.pop(node, None)
        print(f"[disconnect] {node}  unique={sum(counts.values())} dups={dups} by type={counts}")


async def stdin_loop():
    loop = asyncio.get_running_loop()
    while True:
        line = (await loop.run_in_executor(None, sys.stdin.readline)).strip()
        if not line or not conns: continue
        c = next(iter(conns.values()))
        cmd, _, rest = line.partition(" ")
        if cmd == "task":
            await c.push("task", {"task_id": str(uuid.uuid4())[:8], "team": "2", "watch": None, "brief": rest or "Go to the reported address", "priority": 1})
        elif cmd == "taskhq":
            await c.push("task", {"task_id": str(uuid.uuid4())[:8], "team": "2", "watch": "4DD0", "case_id": "4DD0", "origin": "hq", "brief": rest or "HQ request: check #4DD0", "priority": 1})
        elif cmd == "update":
            await c.push("update", {"update_id": str(uuid.uuid4())[:8], "kind": "OFFICIAL", "text": rest, "source": "mock", "approved_by": "mock", "expires_ts": int(time.time()) + 3600})
        elif cmd == "view":
            w, pr, *r = rest.split(" ")
            await c.push("case_view", {"cases": [{"watch": w, "priority": int(pr), "reason": " ".join(r), "needs_human": int(pr) == 1, "autopilot": True, "facts": {}}]})
        elif cmd == "ask":
            w, q = rest.split(" ")
            await c.push("tool_calls", {"watch": w, "calls": [{"name": "ask_victim", "arguments": {"id": w, "question_id": q}}]})
        else:
            print("commands: task <text> | taskhq <text> | update <text> | view <id4> <prio> <reason> | ask <id4> <QID>")


async def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8001)
    ap.add_argument("--drop-every", type=int, default=0)
    ap.add_argument("--script")
    args = ap.parse_args()
    script = json.load(open(args.script)) if args.script else None
    async with websockets.serve(lambda ws: handler(ws, args, script), "0.0.0.0", args.port):
        print(f"mock_cc on :{args.port}  drop_every={args.drop_every}")
        await stdin_loop()

if __name__ == "__main__":
    asyncio.run(main())
