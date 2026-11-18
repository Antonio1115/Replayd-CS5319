import asyncio
import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app import config
from app.db import Database
from app.monitor import install_monitor
from app.security import AuthGuard, TokenSigner
from app.services.activity_service import ActivityService
from app.services.auth_service import AuthService
from app.services.catalog_service import CatalogService
from app.services.feed_service import FeedService
from app.services.friend_service import FriendService
from app.services.lastfm_client import LastfmClient
from app.services.lastfm_service import LastfmService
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


def create_app(
    db_path: str | Path | None = None,
    secret: str | None = None,
    itunes: ITunesClient | None = None,
    preload_charts: bool | None = None,
    lastfm: LastfmClient | None = None,
) -> FastAPI:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

    db = Database(db_path or config.DB_PATH)
    auth = AuthGuard(TokenSigner(secret or config.load_secret()))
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
    # Profile goes first so its tables exist before Auth creates the test admin's profile.
    services = [
        profiles,
        catalog,
        activity,
        lastfm_service,
        FriendService(db, auth, profiles=profiles, lastfm=lastfm_service),
        AuthService(db, auth, profiles=profiles),
        ReviewService(db, auth, catalog=catalog, profiles=profiles),
        FeedService(db, auth, profiles=profiles),
    ]
    for service in services:
        service.init_schema()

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

    app = FastAPI(title="Replayd — Client-Server Architecture", lifespan=lifespan)

    for service in services:
        app.include_router(service.routes())
    # Admin-only log of recent API requests (the Server Monitor page).
    app.state.request_log = install_monitor(app, auth)

    @app.get("/api/health", tags=["health"])
    async def health():
        return {"status": "ok", "architecture": "client-server"}

    _mount_frontend(app, config.FRONTEND_DIST)
    return app
