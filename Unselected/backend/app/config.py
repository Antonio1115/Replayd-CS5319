import os
import secrets
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
DB_PATH = Path(os.getenv("REPLAYD_DB", BASE_DIR / "replayd_eda.db"))
FRONTEND_DIST = BASE_DIR.parent / "frontend" / "dist"
ITUNES_BASE_URL = "https://itunes.apple.com"
CHARTS_BASE_URL = "https://rss.marketingtools.apple.com/api/v2/us/music/most-played"
SEED_CATALOG = BASE_DIR / "app" / "data" / "seed_catalog.json"

# Fetch Apple's current top charts on startup (the bundled seed list always loads).
PRELOAD_CHARTS = os.getenv("REPLAYD_PRELOAD_CHARTS", "1") not in ("0", "false", "no")

# Artificial dispatch delay, used to make eventual consistency visible during demos.
EVENT_DELAY_MS = int(os.getenv("REPLAYD_EVENT_DELAY_MS", "0"))


def load_secret() -> str:
    env_secret = os.getenv("REPLAYD_SECRET")
    if env_secret:
        return env_secret
    secret_file = BASE_DIR / ".replayd_secret"
    if secret_file.exists():
        return secret_file.read_text().strip()
    secret = secrets.token_hex(32)
    secret_file.write_text(secret)
    return secret
