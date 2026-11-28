import asyncio
import json
import urllib.request

import websockets


def test_virtual_watch_sos_ask_yes(server):
    """C8: a browser phone presses SOS → a case appears; an ASK arrives; YES returns."""
    hub = server.hub
    j = server.call(hub.new_judge)
    page = urllib.request.urlopen(f"{server.http}/v/{j['code']}").read().decode()
    assert j["id4"] in page

    async def go():
        async with websockets.connect(f"{server.url}/ws/virtual/{j['id4']}") as ws:
            snap = {"schema": "cairn.watch.v1", "device_id": j["id4"], "mode": "LINKED", "body_state": {"label": "sos"},
                    "vitals": {"hr_bpm": None, "hr_trend": None}, "motion": None,
                    "interaction": {"screen": "SOS", "sos_active": True, "sos_count": 1, "lang": "en"}}
            await ws.send(json.dumps({"t": "snap", "data": snap}))
            await ws.send(json.dumps({"t": "evt", "data": "EVT,sos"}))
            cmd = None
            for _ in range(20):
                m = json.loads(await asyncio.wait_for(ws.recv(), 5))
                if m["t"] == "cmd" and m["data"].startswith("ASK,"):
                    cmd = m["data"]
                    break
            assert cmd == "ASK,MOVE_IF_HEAR,7"
            c = hub.store.case(j["id4"])
            assert c["channel"] == "virtual" and c["priority"] == 1
            assert (c["watch"]["proximity"]["band"]) == "unknown"
            await ws.send(json.dumps({"t": "evt", "data": "EVT,answer,MOVE_IF_HEAR,yes,touch"}))
            await asyncio.sleep(0.5)
            c = hub.store.case(j["id4"])
            assert c["answers"]["MOVE_IF_HEAR"] == "yes" and (c["open_question"] or {}).get("qid") != "MOVE_IF_HEAR"
    asyncio.run(go())


def test_judge_cap(server):
    hub = server.hub
    for _ in range(4):
        server.call(hub.new_judge)
    try:
        server.call(hub.new_judge)
        assert False
    except ValueError:
        pass
