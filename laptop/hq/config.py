"""HQ configuration (GLOBAL.md §3). Secrets come only from env vars (loaded from the repo's .env, never printed)."""
from __future__ import annotations

import os
from pathlib import Path

HQ_DIR = Path(__file__).resolve().parent
LAPTOP_DIR = HQ_DIR.parent
REPO = LAPTOP_DIR.parent
DATA = HQ_DIR / "data"
DOCS_DIR = DATA / "docs"
DB_PATH = DATA / "hq.sqlite"
TOOLS_PATH = LAPTOP_DIR / "cc" / "tools.json"
JOB_DESCRIPTION = REPO / "distil" / "coordinator" / "job_description.json"
TOPUP_DIR = REPO / "distil" / "coordinator" / "topups"


def load_env() -> None:
    """Load KEY=VALUE lines from the first .env found walking up from the repo (worktrees share the main one)."""
    for d in [REPO, *REPO.parents]:
        f = d / ".env"
        if f.is_file():
            for line in f.read_text().splitlines():
                line = line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                k, v = line.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))
            return


load_env()

GEMINI_MODEL = os.environ.get("GEMINI_MODEL") or "gemini-4-neon"
# Uplink notion: HQ only talks to the cloud while this is on (toggle via POST /api/uplink or HQ_UPLINK=0).
UPLINK_DEFAULT = os.environ.get("HQ_UPLINK", "1") != "0"

FUSION_MIN_GAP_S = 120          # §11: at most 1 fusion run per 2 min
FUSION_EVERY_S = 600            # §4: every 10 min while the uplink is on
AUDIT_PER_POST_HOUR = 20        # §11
AUDIT_MIN_GAP_S = 900           # §5: at most every 15 min per post
AUDIT_SAMPLE_N = int(os.environ.get("HQ_AUDIT_N", "20"))
AUDIT_PARALLEL = 4
STALE_MIN = 30                  # §4 rule: data_age above 30 min must be called stale
MAX_TOOL_ROUNDS = 6
NEON_TIMEOUT_S = 60
NEON_TEMPERATURE = 0.2
MAX_PROPOSALS = 5

# Valley bounding box (polygons must lie inside it)
BBOX = {"lat_min": 50.48, "lat_max": 50.61, "lng_min": 6.93, "lng_max": 7.36}

# Command posts along the Ahr. cc-5 Sinzig is the real live post; cc-1..cc-4 are simulated (laptop/hq/synth).
# `nodes`: street-node (rescuer phone) sectors as (lat, lng) centres. Events carry no coordinates, so HQ places a
# case at its street node's sector with a deterministic offset: positions are APPROXIMATE (sector level), by design.
POSTS = {
    "cc-1": {"name": "Altenahr", "lat": 50.5160, "lng": 6.9880, "teams": ["A", "B"], "simulated": True,
             "nodes": {"P1": (50.5172, 6.9851), "P2": (50.5141, 6.9918), "P3": (50.5125, 6.9790)}},
    "cc-2": {"name": "Mayschoß", "lat": 50.5195, "lng": 7.0130, "teams": ["C"], "simulated": True,
             "nodes": {"P1": (50.5201, 7.0112), "P2": (50.5228, 7.0187)}},
    "cc-3": {"name": "Dernau", "lat": 50.5355, "lng": 7.0450, "teams": ["D", "E", "F"], "simulated": True,
             "nodes": {"P1": (50.5340, 7.0418), "P2": (50.5362, 7.0475), "P3": (50.5318, 7.0352), "P4": (50.5381, 7.0521)}},
    "cc-4": {"name": "Bad Neuenahr-Ahrweiler", "lat": 50.5440, "lng": 7.1130, "teams": ["G", "H", "J"], "simulated": True,
             "nodes": {"P1": (50.5428, 7.1095), "P2": (50.5446, 7.1182), "P3": (50.5410, 7.0980), "P4": (50.5458, 7.1265)}},
    "cc-5": {"name": "Sinzig", "lat": 50.5440, "lng": 7.2470, "teams": [], "simulated": False,
             "nodes": {"P1": (50.5445, 7.2470), "P2": (50.5452, 7.2490), "virtual": (50.5440, 7.2460), "sim": (50.5436, 7.2482)}},
}
LIVE_SITE = os.environ.get("HQ_LIVE_SITE", "cc-5")
# The live post's local read-only feed (COMMAND §14.6). Used so HQ (and the AI) see Sinzig even before it syncs to the Cloud.
LIVE_FEED_URL = os.environ.get("HQ_LIVE_FEED_URL", "http://localhost:8001/api/hq_feed")
HQ_SITE = "hq"   # HQ's own rows in the Cloud table (kind hq_decision)


def ch_settings() -> dict:
    return {"host": os.environ.get("CLICKHOUSE_HOST", ""), "port": int(os.environ.get("CLICKHOUSE_PORT") or 8443),
            "username": os.environ.get("CLICKHOUSE_USER") or "default", "password": os.environ.get("CLICKHOUSE_PASSWORD", ""),
            "secure": True}
