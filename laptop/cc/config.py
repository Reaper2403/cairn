"""CAIRN command centre constants (COMMAND.md §17) and paths. Secrets come only from env vars (.env)."""
import os
from pathlib import Path

CC_DIR = Path(__file__).resolve().parent
LAPTOP_DIR = CC_DIR.parent
DATA_DIR = Path(os.environ.get("CAIRN_DATA_DIR", LAPTOP_DIR / "data"))
SQLITE_PATH = DATA_DIR / "cc.sqlite"
CHDB_PATH = DATA_DIR / "events.chdb"
TOOLS_PATH = CC_DIR / "tools.json"
PROMPT_V0_PATH = CC_DIR / "prompts" / "coordinator_v0.txt"
# Frozen Distil prompt (COMMAND §7.3); used when present, else coordinator_v0.txt
DISTIL_JOB_PATH = LAPTOP_DIR.parent / "distil" / "coordinator" / "job_description.json"

# §17
AUTO_DISPATCH = os.environ.get("CAIRN_AUTO_DISPATCH", "0") == "1"  # A1 auto-dispatch for P1 + checker pass (user-approved 2026-11-29)
MODEL_TIMEOUT_S = float(os.environ.get("CAIRN_MODEL_TIMEOUT_S", "25"))  # distilled 2B on an M4: 6–13 s per decision
LLAMA_SLOTS = 2
PHRASE_MIN_GAP_S = 60
QUESTION_TTL_S = 60
MAX_Q_PER_10MIN = 6
REALERT_S = 120
APPROVAL_TTL_S = 600
LOST_S = 120
CASEVIEW_MIN_GAP_S = 2
CASEVIEW_FULL_S = 10
SYNC_EVERY_S = 30
TAVILY_EVERY_S = 600
JUDGE_MAX = 4
AREA = "Ahrweiler"
SITE = "cc-5"  # HQ's id for the real post (Sinzig); cc-1..cc-4 are HQ's simulated posts
POST_NAME = "Sinzig"
POST_NAMES = {"cc-1": "Altenahr", "cc-2": "Mayschoß", "cc-3": "Dernau", "cc-4": "Bad Neuenahr-Ahrweiler", "cc-5": "Sinzig"}  # HQ config
HQ_URL = os.environ.get("CAIRN_HQ_URL", "http://127.0.0.1:8010")
HQ_POLL_S = 10

# Protocol (PHONE §5)
SEQ_GAP_BUFFER_S = 5
OUTBOX_CAP = 1000
TOOL_CALLS_MAX_AGE_S = 60
RETRY_MAX_S = 30

PORT = 8001
LLAMA_URL = os.environ.get("CAIRN_LLAMA_URL", "http://127.0.0.1:8080")
TAVILY_DOMAINS = ["dwd.de", "warnung.bund.de", "bbk.bund.de", os.environ.get("CAIRN_LOCAL_AUTHORITY_DOMAIN", "kreis-ahrweiler.de")]
GEMINI_MIN_GAP_S = 5
GEMINI_MAX_AGE_S = 60
UPDATE_TTL_S = 6 * 3600
SIM_TEAM_ACCEPT_S = 5
SIM_TEAM_DONE_S = 60


def load_env():
    """Load KEY=VALUE lines from the nearest .env up the tree into os.environ (never printed)."""
    for d in [LAPTOP_DIR.parent, *LAPTOP_DIR.parent.parents]:
        p = d / ".env"
        if p.is_file():
            for line in p.read_text().splitlines():
                line = line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                k, v = line.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))
            return True
    return False
