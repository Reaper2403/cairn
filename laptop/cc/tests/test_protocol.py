import asyncio
import json

from cc.protocol import Dedup, Orderer, Outbox, envelope
from mock_street import MockPhone

SNAP = json.load(open(__import__("pathlib").Path(__file__).resolve().parents[2] / "fixtures" / "snapshot_v1.json"))


def m(seq, t="snapshot"):
    return {"type": t, "id": f"id{seq}", "seq": seq}


def test_orderer_reorders_and_skips_gaps():
    o = Orderer(5)
    assert [x["seq"] for x in o.push(m(1, "hello"), now=0)] == [1]
    assert o.push(m(3), now=1) == []
    assert [x["seq"] for x in o.push(m(2), now=1.5)] == [2, 3]
    assert o.push(m(5), now=2) == []
    assert o.flush_expired(now=4) == []
    assert [x["seq"] for x in o.flush_expired(now=7.1)] == [5]
    assert o.gaps == [(4, 4)]
    # hello resets seq
    assert [x["seq"] for x in o.push(m(1, "hello"), now=8)] == [1]


def test_dedup():
    d = Dedup()
    assert d.check_and_add("a") and not d.check_and_add("a") and d.check_and_add("b")


def test_outbox_latest_only_and_never_drop_tasks():
    ob = Outbox(cap=3)
    ob.add(envelope("case_view", "CC", {"n": 1}))
    ob.add(envelope("case_view", "CC", {"n": 2}))
    assert [i["env"]["payload"]["n"] for i in ob.items.values()] == [2]
    for i in range(4):
        ob.add(envelope("task", "CC", {"i": i}))
    assert sum(1 for i in ob.items.values() if i["env"]["type"] == "task") == 4  # tasks are never dropped


def test_street_acks_dedup_and_seq_reordering(server):
    async def go():
        ph = MockPhone(server.url, "P1", verbose=False)
        await ph.connect()
        await ph.wait_for(lambda x: x["type"] == "hello_ack")
        await ph.wait_for(lambda x: x["type"] == "case_view")
        env = await ph.send("snapshot", {"watch": "4DD0", "snapshot": SNAP})
        await ph.resend(env)                      # duplicate id → ignored
        # out of order: seq+2 first, then seq+1
        s = ph.seq
        await ph.send("watch_event", {"watch": "4DD0", "line": "EVT,check,ok"}, seq=s + 2)
        await ph.send("watch_event", {"watch": "4DD0", "line": "EVT,answer,ARE_YOU_OK,yes,touch"}, seq=s + 1)
        ph.seq = s + 2
        await asyncio.sleep(1.0)
        assert all(i in ph.acked for i in ph.sent), "every message acked"
        h = server.hub.store.case("4DD0")["history"]
        assert any("ARE_YOU_OK -> yes" in x or "answer ARE_YOU_OK" in x for x in h)
        ia = next(i for i, x in enumerate(h) if "ARE_YOU_OK" in x)
        ic = next(i for i, x in enumerate(h) if "check ok" in x)
        assert ia < ic, "processed in seq order"
        # duplicate ignored: exactly one snapshot processed → one case, one new-case note
        assert sum(1 for n in server.hub.notes if "new case 4DD0" in n) == 1
        await ph.close()
    asyncio.run(go())


def test_case_view_within_2s_after_change(server):
    async def go():
        ph = MockPhone(server.url, "P1", verbose=False)
        await ph.connect()
        await ph.wait_for(lambda x: x["type"] == "case_view")
        await asyncio.sleep(2.1)
        await ph.send("snapshot", {"watch": "4DD0", "snapshot": SNAP})
        t0 = asyncio.get_event_loop().time()
        cv = await ph.wait_for(lambda x: x["type"] == "case_view" and any(c["watch"] == "4DD0" for c in x["payload"]["cases"]), timeout=3)
        assert asyncio.get_event_loop().time() - t0 <= 2.5
        assert cv["payload"]["cases"][0]["priority"] == 1  # sos_active in the fixture
        await ph.close()
    asyncio.run(go())
