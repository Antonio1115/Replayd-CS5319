import os
import secrets
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
DB_PATH = Path(os.getenv("REPLAYD_DB", BASE_DIR / "replayd_eda.db"))
FRONTEND_DIST = BASE_DIR.parent / "frontend" / "dist"
ITUNES_BASE_URL = "https://itunes.apple.com"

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
