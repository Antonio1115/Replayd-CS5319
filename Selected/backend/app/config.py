import os
import secrets
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent


def load_env_file(path: Path) -> None:
    """Read KEY=value lines from a .env file into the environment. Values already set (for example in
    the terminal) win. Blank lines and # comments are skipped, and surrounding quotes are removed."""
    if not path.is_file():
        return
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        key, value = key.strip().removeprefix("export ").strip(), value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1]
        os.environ.setdefault(key, value)


# Private settings such as API keys can live in backend/.env (git-ignored) instead of the terminal.
load_env_file(BASE_DIR / ".env")

DB_PATH = Path(os.getenv("REPLAYD_DB", BASE_DIR / "replayd_cs.db"))
# A postgresql:// URL (for example from Neon) switches the server to Postgres. Without it, the server
# uses the SQLite file above, which is handy for local development.
DATABASE_URL = os.getenv("DATABASE_URL", "")
FRONTEND_DIST = BASE_DIR.parent / "frontend" / "dist"
ITUNES_BASE_URL = "https://itunes.apple.com"
CHARTS_BASE_URL = "https://rss.marketingtools.apple.com/api/v2/us/music/most-played"
SEED_CATALOG = BASE_DIR / "app" / "data" / "seed_catalog.json"

# Optional: link Last.fm accounts to show what friends are listening to (including on Spotify, if they
# scrobble it to Last.fm). Create a free API account at https://www.last.fm/api/account/create.
LASTFM_API_KEY = os.getenv("LASTFM_API_KEY", "")
LASTFM_SHARED_SECRET = os.getenv("LASTFM_SHARED_SECRET", "")
LASTFM_API_URL = "https://ws.audioscrobbler.com/2.0/"

# Optional admin account, created (or made an admin) on startup. There is no built-in admin with a
# default password; set these in backend/.env or on the host, or use `python -m app.manage make-admin`.
ADMIN_USERNAME = os.getenv("REPLAYD_ADMIN_USERNAME", "")
ADMIN_PASSWORD = os.getenv("REPLAYD_ADMIN_PASSWORD", "")

# Fetch Apple's current top charts on startup (the bundled seed list always loads).
PRELOAD_CHARTS = os.getenv("REPLAYD_PRELOAD_CHARTS", "1") not in ("0", "false", "no")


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
