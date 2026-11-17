import asyncio
import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app import config
from app.db import Database
from app.events import EventRouter
from app.events.monitor_api import build_monitor_routes
from app.security import AuthGuard, TokenSigner
from app.services.auth_service import AuthService
from app.services.catalog_service import CatalogService
from app.services.feed_service import FeedService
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
    event_delay_ms: int | None = None,
    itunes: ITunesClient | None = None,
    preload_charts: bool | None = None,
) -> FastAPI:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

    db = Database(db_path or config.DB_PATH)
    router = EventRouter(db, delay_ms=config.EVENT_DELAY_MS if event_delay_ms is None else event_delay_ms)
    auth = AuthGuard(TokenSigner(secret or config.load_secret()))
    itunes = itunes or ITunesClient()

    services = [
        AuthService(db, router, auth),
        ProfileService(db, router, auth),
        ReviewService(db, router, auth),
        CatalogService(
            db,
            router,
            auth,
            itunes=itunes,
            seed_path=config.SEED_CATALOG,
            preload_charts=config.PRELOAD_CHARTS if preload_charts is None else preload_charts,
        ),
        FeedService(db, router, auth),
    ]
    for service in services:
        service.init_schema()
        service.register_subscriptions()

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        await router.start()
        # Startup work such as fetching charts runs in the background so the server is usable right away.
        startup_tasks = [asyncio.create_task(service.on_startup()) for service in services]
        yield
        for task in startup_tasks:
            task.cancel()
        await asyncio.gather(*startup_tasks, return_exceptions=True)
        await router.stop()
        await itunes.close()

    app = FastAPI(title="Replayd — Event-Driven Architecture", lifespan=lifespan)
    app.state.event_router = router

    for service in services:
        app.include_router(service.routes())
    app.include_router(build_monitor_routes(router, auth))

    @app.get("/api/health", tags=["health"])
    async def health():
        return {"status": "ok", "architecture": "event-driven"}

    _mount_frontend(app, config.FRONTEND_DIST)
    return app
