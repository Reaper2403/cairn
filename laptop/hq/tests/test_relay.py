"""HQ relay loop (G8): outbox contents and plain request statuses, offline (temp DB, no feed)."""
import json
import time

import pytest

from hq import config, db, relay, tools_ch


@pytest.fixture()
def tmpdb(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "DB_PATH", tmp_path / "hq.sqlite")
    monkeypatch.setattr(db, "_conn", None)
    monkeypatch.setattr(tools_ch, "_live_feed", lambda: None)
    relay._feed_cache.update(t=0, reqs={})
    yield
    db._conn = None
    tools_ch._LAST_UP.update(feed=None, ts=None)   # don't leak a fake live feed into other tests
    tools_ch._cache.clear()


def add(pid, kind, args, status="approved", decided=None):
    db.ex("INSERT INTO proposal VALUES(?,?,?,?,?,?,?,?,?,?,?,?)", (pid, "run", kind, args.get("post"), json.dumps(args), "r", None, "[]", status,
                                                                   time.time(), decided or time.time(), 1))
    return db.one("SELECT * FROM proposal WHERE id=?", (pid,))


def test_sim_post_never_waits_forever(tmpdb):
    p = add("p-1", "reprioritise", {"post": "cc-3", "case_ids": ["4DD0"], "to_priority": 1, "reason": "cc-3 2 P2 in zone z-5ed7497537 [s1]"})
    assert relay.status(p)["text"].startswith("Approved (simulated) · sent to Post Dernau")
    old = add("p-2", "preposition", {"resource": "boat", "from_post": "cc-1", "to_post": "cc-2", "reason": "x 1"}, decided=time.time() - 120)
    st = relay.status(old)
    assert st["status"] == "accepted" and "(simulated)" in st["text"] and "relay by radio (concept)" in st["text"]


def test_live_post_status_from_feed(tmpdb):
    p = add("p-3", "reprioritise", {"post": "cc-5", "case_ids": ["4DD0"], "to_priority": 1, "reason": "cc-5 1 P2"})
    assert relay.status(p)["text"].startswith("Sent to Post Sinzig · waiting for the post")
    db.kv_set("relay:p-3", {"request_id": "p-3", "status": "accepted", "ts": time.time(), "team": "1"})
    st = relay.status(p)
    assert st["status"] == "accepted" and "Team 1 en route" in st["text"]
    db.kv_set("relay:p-3", {"request_id": "p-3", "status": "declined", "ts": time.time(), "note": "need it here"})
    assert relay.status(p)["text"].endswith("declined " + time.strftime("%H:%M") + ": need it here")
    assert relay.outbox("cc-5") == []          # declined requests leave the outbox


def test_outbox_plain_and_targeted(tmpdb):
    add("p-4", "reprioritise", {"post": "cc-5", "case_ids": ["4DD0", "7A1C"], "to_priority": 1, "reason": "cc-5: 2 P2 inside zone z-5ed7497537 [s1, s8]"})
    add("p-5", "reprioritise", {"post": "cc-3", "case_ids": ["AAAA"], "to_priority": 1, "reason": "x 1"})
    add("p-6", "blind_spot", {"post": "cc-5", "reason": "1", "suggestion": "x"}, status="pending")
    items = relay.outbox("cc-5")
    assert [i["request_id"] for i in items] == ["p-4"]
    assert items[0]["title"] == "Raise 2 cases to life-threatening (P1)" and items[0]["case_ids"] == ["4DD0", "7A1C"]
    assert "z-5ed" not in items[0]["detail"] and "[s1" not in items[0]["detail"] and "Sinzig" in items[0]["detail"]


def test_zone_acknowledged_and_declined_move_text(tmpdb):
    z = add("p-7", "risk_zone", {"hazard": "water", "level": "high", "outlook": "now", "rationale": "x [s1]"})
    db.kv_set("relay:p-7", {"hq_id": "p-7", "status": "accepted", "ts": time.time()})
    assert relay.status(z, "cc-5")["text"].startswith("Zone acknowledged by Sinzig")
    m = add("p-8", "preposition", {"resource": "rescue_team", "from_post": "cc-5", "to_post": "cc-4", "reason": "cc-4 11 P1"})
    db.kv_set("relay:p-8", {"hq_id": "p-8", "status": "declined", "ts": time.time(), "note": "4 P1, 1 team"})
    assert relay.status(m)["text"].endswith(": 4 P1, 1 team")


def test_sources_filter_off_topic_and_old():
    from hq import sources
    assert not sources.relevant("Bombenfund in Dernau – Evakuierung", "Hochwasser Hochwasser Hochwasser", "https://kreis-ahrweiler.de/x")
    assert not sources.relevant("Aktualisierung: Hochwasserwarnung (Stand: 09.01.2025)", "", "https://kreis-ahrweiler.de/2025")
    assert sources.relevant("Lagebericht: Starkregen und Hochwasser an der Ahr", "", "https://kreis-ahrweiler.de/lagebericht")
    assert sources.relevant("BERICHT Hochwasser Juli 2021", "Ahr", "https://hochwasser.rlp.de/Hochwasser_im_Juli2021.pdf")


def test_answer_not_downgraded_after_post_restart(tmpdb, monkeypatch):
    p = add("p-9", "risk_zone", {"hazard": "water", "level": "high", "outlook": "now", "rationale": "x"})
    db.kv_set("relay:p-9", {"hq_id": "p-9", "status": "accepted", "ts": time.time()})
    monkeypatch.setattr(tools_ch, "_live_feed", lambda: {"uplink": True, "hq_requests": [{"hq_id": "p-9", "status": "received", "ts": time.time()}]})
    relay._feed_cache.update(t=0, reqs={})
    assert relay.status(p, "cc-5")["text"].startswith("Zone acknowledged by Sinzig")


def test_demo_reset_clears_live_post_only(tmpdb, monkeypatch):
    from hq import app as hqapp
    monkeypatch.setitem(hqapp.STATE, "uplink", False)   # no Gemini call in tests
    live = config.LIVE_SITE
    add("p-live", "reprioritise", {"post": live, "case_ids": ["4DD0"], "to_priority": 1, "reason": "x"})
    add("p-sim", "reprioritise", {"post": "cc-3", "case_ids": ["S1"], "to_priority": 1, "reason": "x"})
    add("p-zone", "risk_zone", {"reason": "x"}, decided=time.time() - 5)
    add("p-pend", "preposition", {"resource": "team", "from_post": live, "to_post": "cc-2", "reason": "x"}, status="pending")
    db.kv_set("first_seen:4DD0", 1.0)
    db.kv_set("relay:p-live", {"status": "accepted"})
    db.kv_set("summary", {"text": "old", "ts": 1.0})
    tools_ch._LAST_UP.update(feed={"cases": [1]}, ts=1.0)
    assert len(relay.outbox(live)) == 2
    r = hqapp.demo_reset()
    assert r["withdrawn"] == 2 and not r["reassess_started"]
    st = {p["id"]: p["status"] for p in db.rows("SELECT id, status FROM proposal")}
    assert st == {"p-live": "withdrawn", "p-sim": "approved", "p-zone": "approved", "p-pend": "withdrawn"}
    assert relay.outbox(live) == [] and len(relay.outbox("cc-3")) == 2   # sim post keeps its requests and the shared zone
    assert db.kv_get("first_seen:4DD0") is None and db.kv_get("relay:p-live") is None
    assert db.kv_get("summary") == {"text": "old", "ts": 1.0, "stale": True}
    assert tools_ch._LAST_UP["feed"] is None
    add("p-new", "reprioritise", {"post": live, "case_ids": ["4DD0"], "to_priority": 1, "reason": "x"}, decided=time.time() + 1)
    assert [i["id"] for i in relay.outbox(live)] == ["p-new"]


def test_live_post_kpis_straight_from_feed_and_drift(tmpdb, monkeypatch):
    from hq import app as hqapp, neon
    feed = {"schema": "cairn.hq.v1", "uplink": True, "ts": time.time(),
            "kpis": {"located": 5, "p1_open": 3, "teams_free": 1, "needs_human": 3, "p1_waiting_no_team": 2},
            "teams": [{"id": "1", "status": "free"}, {"id": "2", "status": "busy"}],
            "cases": [{"id": "S01", "channel": "sim", "simulated": True, "priority": 1, "state": "open", "needs_human": False, "journey": []}]}
    monkeypatch.setattr(tools_ch, "_live_feed", lambda: feed)
    posts = {config.LIVE_SITE: {"simulated": True}}
    tools_ch._merge_live_feed(posts, [], time.time())
    p = posts[config.LIVE_SITE]
    assert (p["p1_open"], p["teams_free"], p["needs_human"], p["p1_waiting_no_team"], p["simulated"]) == (3, 1, 3, 2, False)
    v = {"posts": posts}
    db.kv_set("summary", {"text": "x", "live_kpis": neon.live_kpis(v)})
    assert hqapp.live_drift(v) == {}
    feed["kpis"] = dict(feed["kpis"], p1_open=0, teams_free=2)
    tools_ch._merge_live_feed(posts, [], time.time())
    assert hqapp.live_drift({"posts": posts}) == {"p1_open": (3, 0), "teams_free": (1, 2)}
