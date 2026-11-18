import asyncio
import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app import config
from app.db import open_database
from app.monitor import install_monitor
from app.security import AuthGuard, TokenSigner
from app.services.account_service import AccountService
from app.services.activity_service import ActivityService
from app.services.auth_service import AuthService
from app.services.catalog_service import CatalogService
from app.services.feed_service import FeedService
from app.services.friend_service import FriendService
from app.services.lastfm_client import LastfmClient
from app.services.lastfm_service import LastfmService
from app.services.moderation_service import ModerationService
from app.services.itunes_client import ITunesClient
from app.services.profile_service import ProfileService
from app.services.review_service import ReviewService


def _mount_frontend(app: FastAPI, dist: Path) -> None:
    index = dist / "index.html"
    if not index.exists():
        return
    app.mount("/assets", StaticFiles(directory=dist / "assets"), name="assets")
    dist_root = dist.resolve()

    @app.get("/{full_path:path}", include_in_schema=False)
    async def spa(full_path: str):
        if full_path.startswith("api/"):
            raise HTTPException(404, "Not found")
        candidate = (dist / full_path).resolve()
        if full_path and candidate.is_file() and dist_root in candidate.parents:
            return FileResponse(candidate)
        return FileResponse(index)


# Browsers enforce these on every page: no framing by other sites (clickjacking), no guessing content
# types, no sending full URLs to other sites, and only loading scripts from Replayd itself. Images and
# audio previews come from Apple (and Last.fm), which is why img-src and media-src allow https:.
SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "strict-origin-when-cross-origin",
    "Permissions-Policy": "camera=(), microphone=(), geolocation=()",
    "Content-Security-Policy": (
        "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data: https:; "
        "media-src https:; font-src 'self' data:; connect-src 'self'; frame-ancestors 'none'; "
        "base-uri 'self'; form-action 'self'"
    ),
}


def install_security_headers(app: FastAPI) -> None:
    @app.middleware("http")
    async def add_security_headers(request: Request, call_next):
        response = await call_next(request)
        for name, value in SECURITY_HEADERS.items():
            # FastAPI's interactive /docs page loads its scripts from a CDN, so it keeps its own policy.
            if name == "Content-Security-Policy" and request.url.path.startswith(("/docs", "/redoc")):
                continue
            response.headers.setdefault(name, value)
        if request.url.scheme == "https":  # tell browsers to always use HTTPS for this site
            response.headers.setdefault("Strict-Transport-Security", "max-age=31536000; includeSubDomains")
        return response


def create_app(
    db_path: str | Path | None = None,  # a SQLite path or a postgresql:// URL
    secret: str | None = None,
    itunes: ITunesClient | None = None,
    preload_charts: bool | None = None,
    lastfm: LastfmClient | None = None,
    admin: tuple[str, str] | None = None,
) -> FastAPI:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

    db = open_database(db_path or config.DATABASE_URL or config.DB_PATH)
    logging.getLogger("replayd").info("Database: %s", db.describe())
    auth = AuthGuard(TokenSigner(secret or config.load_secret()), db)
    if admin is None and config.ADMIN_USERNAME and config.ADMIN_PASSWORD:
        admin = (config.ADMIN_USERNAME, config.ADMIN_PASSWORD)
    itunes = itunes or ITunesClient()

    # Services are wired to each other directly. ReviewService, for example,
    # holds references to CatalogService and ProfileService and calls them.
    catalog = CatalogService(
        db,
        auth,
        itunes=itunes,
        seed_path=config.SEED_CATALOG,
        preload_charts=config.PRELOAD_CHARTS if preload_charts is None else preload_charts,
    )
    activity = ActivityService(db, auth, catalog=catalog)
    lastfm = lastfm or LastfmClient(config.LASTFM_API_KEY, config.LASTFM_SHARED_SECRET)
    lastfm_service = LastfmService(db, auth, client=lastfm, signer=auth.signer)
    profiles = ProfileService(db, auth, activity=activity)
    activity.profiles = profiles  # each calls the other: Top 4 activity, and the listening-sharing switch
    accounts = AuthService(db, auth, profiles=profiles, admin=admin)
    reviews = ReviewService(db, auth, catalog=catalog, profiles=profiles)
    # Listed in table-dependency order: Postgres only creates a table once the tables it references
    # exist (users first, then catalog_items, then everything that points at them).
    services = [
        accounts,
        catalog,
        profiles,
        FriendService(db, auth, profiles=profiles, lastfm=lastfm_service),
        activity,
        lastfm_service,
        reviews,
        FeedService(db, auth, profiles=profiles),
        AccountService(db, auth, catalog=catalog),
        ModerationService(db, auth, reviews=reviews, accounts=accounts, profiles=profiles, catalog=catalog),
    ]
    for service in services:
        service.init_schema()
    for service in services:  # starting data, once every table exists
        service.seed()

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        # Startup work such as fetching charts runs in the background so the server is usable right away.
        startup_tasks = [asyncio.create_task(service.on_startup()) for service in services]
        yield
        for task in startup_tasks:
            task.cancel()
        await asyncio.gather(*startup_tasks, return_exceptions=True)
        await itunes.close()
        await lastfm.close()
        db.close()

    app = FastAPI(title="Replayd — Client-Server Architecture", lifespan=lifespan)

    for service in services:
        app.include_router(service.routes())
    # Admin-only log of recent API requests (the Server Monitor page).
    app.state.request_log = install_monitor(app, auth)
    app.state.db = db
    install_security_headers(app)

    @app.get("/api/health", tags=["health"])
    async def health():
        return {"status": "ok", "architecture": "client-server", "database": db.describe()}

    _mount_frontend(app, config.FRONTEND_DIST)
    return app
