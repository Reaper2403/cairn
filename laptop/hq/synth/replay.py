"""Replay the SIMULATED posts cc-1..cc-4 into ClickHouse Cloud like real syncs (COMMAND §14.1).

    .venv/bin/python -m hq.synth.replay --reset            # wipe sim rows, start the incident 235 min ago (now = 09:55 in the story)
    .venv/bin/python -m hq.synth.replay                    # continue the same incident (anchor kept in data/replay_state.json)
    .venv/bin/python -m hq.synth.replay --at 120 --once    # backfill up to minute 120 and exit
At the end of the timeline it resets and replays again (use --no-loop to exit instead); a failed insert is retried.

Rows only reach the Cloud when their post's uplink window is open (dashboard schedule), in bursts every 30 s, with a
`sync` row per burst. Real time by default (--speed 1), so data ages are real. Every row is source='sim'.
cc-5 (the real post) is never written here: its rows come from the real command centre's sync.
"""
from __future__ import annotations

import argparse
import json
import time

from .. import ch, config
from . import gen

STATE = config.DATA / "replay_state.json"


def reset() -> None:
    ch.ensure_table()
    ch.client().command("DELETE FROM events WHERE source = 'sim'")
    STATE.unlink(missing_ok=True)
    print("deleted all source='sim' rows")
    if config.DB_PATH.exists():   # HQ outputs refer to the old incident: clear them (fetched sources are kept)
        from .. import db
        for t in ("proposal", "risk_zone", "audit_item"):
            db.ex(f"DELETE FROM {t}")
        db.ex("DELETE FROM kv WHERE k IN ('summary', 'last_fusion') OR k LIKE 'audit_%'")
        ch.client().command(f"DELETE FROM events WHERE site = '{config.HQ_SITE}'")
        print("cleared HQ proposals, zones, audit items and hq_decision rows")


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--reset", action="store_true", help="delete all source='sim' rows and start a new incident")
    ap.add_argument("--seed", type=int, default=20210714)
    ap.add_argument("--at", type=float, default=235.0, help="scenario minute that 'now' corresponds to on a fresh start")
    ap.add_argument("--speed", type=float, default=1.0, help=">1 compresses the future (row times then run ahead of the wall clock)")
    ap.add_argument("--once", action="store_true", help="backfill up to now and exit")
    ap.add_argument("--no-loop", action="store_true", help="exit at the end of the timeline (default: reset and start again)")
    a = ap.parse_args(argv)
    config.DATA.mkdir(parents=True, exist_ok=True)
    if a.reset:
        reset()
    while True:   # demo day: at the end of the timeline wipe and replay again, so the simulated posts never go stale
        ended = _run(a)
        if a.once or a.no_loop or not ended:
            return
        print(time.strftime("%H:%M:%S"), "end of timeline: resetting and replaying from minute", a.at, flush=True)
        reset()


def _run(a) -> bool:
    st = json.loads(STATE.read_text()) if STATE.exists() else {}
    if not st or st.get("seed") != a.seed:
        st = {"seed": a.seed, "anchor": time.time() - a.at * 60, "done_until": -1.0}
    anchor = st["anchor"]
    rows = gen.generate(seed=a.seed, anchor=anchor)
    rows = [r for r in rows if r["synced_at"] is not None]
    rows.sort(key=lambda r: (r["synced_at"], r["version"]))
    ch.ensure_table()
    wall0, sim0 = time.time(), (time.time() - anchor) / 60
    print(f"incident start {time.strftime('%H:%M', time.localtime(anchor))} local; now = minute {sim0:.1f}; {len(rows)} rows scheduled")
    done = st["done_until"]
    while True:
        now_min = sim0 + (time.time() - wall0) / 60 * a.speed
        batch = [r for r in rows if done < r["synced_at"] <= now_min]
        if batch:
            try:
                n = ch.insert(batch)
            except Exception as e:   # network blip: keep the loop alive, retry the same batch next tick
                print(time.strftime("%H:%M:%S"), "insert failed, retrying:", type(e).__name__, flush=True)
                time.sleep(10)
                continue
            per = {}
            for r in batch:
                per[r["site"]] = per.get(r["site"], 0) + 1
            print(time.strftime("%H:%M:%S"), f"minute {now_min:6.1f}", " ".join(f"{k} +{v}" for k, v in sorted(per.items())), f"({n} rows)", flush=True)
            done = max(r["synced_at"] for r in batch)
            st["done_until"] = done
            STATE.write_text(json.dumps(st))
        if a.once:
            return False
        if now_min > gen.T_END + 1:
            return True
        time.sleep(5)


if __name__ == "__main__":
    main()
