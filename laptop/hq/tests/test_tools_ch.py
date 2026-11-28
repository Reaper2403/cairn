"""G2: query tools against a fixture table in ClickHouse Cloud (skipped without CLICKHOUSE_HOST). Creates and drops hq_test_events."""
import json
import os
import time

import pytest

from hq import ch, config, tools_ch
from hq.synth import gen

pytestmark = pytest.mark.skipif(not os.environ.get("CLICKHOUSE_HOST"), reason="needs ClickHouse Cloud")
T = "hq_test_events"


@pytest.fixture(scope="module")
def table():
    config.LIVE_FEED_URL = "http://127.0.0.1:9/none"   # fixture data only: no live-post feed merged in
    ch.client().command(ch.DDL.replace("events", T, 1))
    ch.client().command(f"TRUNCATE TABLE {T}")
    rows = [r for r in gen.PostGen("cc-2", 3, time.time() - 200 * 60).generate() if r["synced_at"] is not None and r["t"] <= 200]
    for r in rows:
        r["ts"] = time.time() - (200 - r["t"]) * 60
    cols = ch.COLS
    from datetime import datetime, timezone
    data = [[r["site"], r["event_id"], datetime.fromtimestamp(r["ts"], tz=timezone.utc), r["node"], r["case_id"], r["kind"], r["payload"], r["source"], r["model_version"], r["version"]] for r in rows]
    ch.client().insert(T, data, column_names=cols)
    ch.client().insert(T, data[:50], column_names=cols)   # duplicates: FINAL must hide them
    yield rows
    ch.client().command(f"DROP TABLE IF EXISTS {T}")


def test_tools_shapes(table):
    v = tools_ch.valley(T, fresh=True)
    assert set(v["posts"]) == set(config.POSTS)
    ids = {r["case_id"] for r in table if r["case_id"]}
    assert {c["id"] for c in v["cases"]} == ids                           # FINAL: no duplicate cases
    po = tools_ch.posts_overview(T)["posts"]
    p2 = next(p for p in po if p["post"] == "cc-2")
    assert set(p2) >= {"open_by_priority", "p1_open", "needs_human", "teams_free", "teams_busy", "last_sync_age_min", "events_per_min"}
    assert p2["simulated"] is True and p2["located_total"] == len(ids)
    da = {d["post"]: d for d in tools_ch.data_age(T)["posts"]}
    assert da["cc-5"]["never_synced"] and da["cc-2"]["last_sync_age_min"] is not None
    a = tools_ch.cases_in_area(50.49, 50.60, 6.94, 7.35, table=T)
    assert a["count"] == sum(1 for c in v["cases"] if c["open"])
    assert all(set(c) == {"id", "post", "priority", "body_state", "still_min", "trapped", "injury", "hazards", "lat", "lng"} for c in a["cases"])
    assert "transcript" not in json.dumps(a)
    tr = tools_ch.trend("cc-2", 240, T)
    assert tr["series"] and set(tr["series"][0]) == {"t", "new_cases", "new_p1", "reached"}
    ts = tools_ch.team_status(T)["posts"]
    assert next(p for p in ts if p["post"] == "cc-2")["teams"][0]["id"] == "C"
