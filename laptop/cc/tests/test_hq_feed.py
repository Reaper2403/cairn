import asyncio
import json
import urllib.request
from pathlib import Path

from mock_street import MockPhone

FX = Path(__file__).parent / "fixtures"


def shape(v):
    if isinstance(v, dict):
        return {k: shape(x) for k, x in v.items()}
    if isinstance(v, list):
        return [shape(v[0])] if v else []
    return "num" if isinstance(v, (int, float)) and not isinstance(v, bool) else type(v).__name__


def test_hq_feed_shape_matches_spec_fixture(server):
    snap = json.loads((FX.parents[2] / "fixtures" / "snapshot_v1.json").read_text())

    async def go():
        ph = MockPhone(server.url, "P1", verbose=False)
        await ph.connect()
        await ph.wait_for(lambda x: x["type"] == "case_view")
        await ph.send("snapshot", {"watch": "4DD0", "snapshot": snap})
        await ph.send("watch_event", {"watch": "4DD0", "line": "EVT,answer,MOVE_IF_HEAR,yes,wrist"})
        await asyncio.sleep(0.8)
        await ph.close()
    asyncio.run(go())
    r = urllib.request.urlopen(f"{server.http}/api/hq_feed")
    assert r.headers["Access-Control-Allow-Origin"] == "*"
    got = json.loads(r.read())
    gold = json.loads((FX / "hq_feed_example.json").read_text())
    assert shape(got) == shape(gold)
    c = got["cases"][0]
    assert c["id"] == "4DD0" and c["priority"] == 1 and c["first_contact_s"] is not None
    assert got["kpis"]["located"] == 1 and got["kpis"]["reached_5min_pct"] == 100 and got["events_per_min"] >= 2
    assert got["uplink"] is False  # served while the uplink is off
    text = json.dumps(got)
    assert "facts" not in text and "transcript" not in text
    assert c["label"] == "Case 4DD0 · Sinzig" and c["simulated"] is False
    assert [j["step"] for j in c["journey"]][:2] == ["found", "triaged"] and c["journey"][0]["by"] == "rescuer phone P1"
    assert got["site"] == "cc-5" and got["kpis"]["p1_waiting_no_team"] == 1
