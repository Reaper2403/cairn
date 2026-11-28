import asyncio
import json
from pathlib import Path

from mock_street import MockPhone


def test_every_inbound_message_and_decision_is_logged(server_chdb):
    snap = json.loads((Path(__file__).resolve().parents[2] / "fixtures" / "snapshot_v1.json").read_text())

    async def go():
        ph = MockPhone(server_chdb.url, "P1", verbose=False)
        await ph.connect()
        await ph.wait_for(lambda x: x["type"] == "case_view")
        e1 = await ph.send("snapshot", {"watch": "4DD0", "snapshot": snap})
        e2 = await ph.send("watch_event", {"watch": "4DD0", "line": "EVT,answer,MOVE_IF_HEAR,yes,wrist"})
        await asyncio.sleep(1.0)
        await ph.close()
        return e1, e2
    e1, e2 = asyncio.run(go())
    log = server_chdb.hub.log
    log.flush()
    rows = log.query("SELECT event_id, kind FROM events FINAL")
    ids = {r["event_id"] for r in rows}
    assert e1["id"] in ids and e2["id"] in ids
    assert sum(1 for r in rows if r["kind"] == "decision") >= 1  # events for one case may coalesce (§7)
    # idempotence with FINAL (chDB allows one session per process, so this lives in the same test)
    store = server_chdb.hub.store
    v0 = store.kv_get("chdb_version")
    log.log("beacon", {"v": 1}, event_id="e1")
    log.log("beacon", {"v": 2}, event_id="e1")  # same event re-written (e.g. a re-sync)
    rows = log.query("SELECT event_id, payload, version FROM events FINAL WHERE event_id = 'e1'")
    assert len(rows) == 1 and json.loads(rows[0]["payload"]) == {"v": 2}
    assert rows[0]["version"] == v0 + 2 == store.kv_get("chdb_version")  # monotonic counter persisted in SQLite
