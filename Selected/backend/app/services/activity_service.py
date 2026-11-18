import sqlite3
from datetime import datetime, timedelta, timezone
from typing import Literal

from fastapi import APIRouter, Depends, status
from pydantic import BaseModel, Field

from app.db import utc_now
from app.security import CurrentUser
from app.services.base import Service
from app.services.catalog_service import CatalogService

# A friend replaying the same preview within this window is shown once, not over and over.
LISTEN_DEDUPE = timedelta(minutes=30)


class ListenIn(BaseModel):
    item_id: str = Field(min_length=1, max_length=64)
    item_type: Literal["album", "song"] = "song"
    title: str = Field(min_length=1, max_length=300)
    artist: str = Field(min_length=1, max_length=300)
    album_title: str | None = Field(default=None, max_length=300)
    artwork_url: str | None = Field(default=None, max_length=500)


class ActivityService(Service):
    """Records things users do that aren't reviews: adding an album to their Top 4, and playing a
    song preview. Friends see these in their activity feed (reviews come from the reviews table).

    Other services call `record` directly, inside their own transaction. The Profile service does
    this when someone saves a new Top 4 album, so the profile change and its activity commit together.
    """

    name = "activity"

    def __init__(self, *args, catalog: CatalogService, **kwargs):
        super().__init__(*args, **kwargs)
        self.catalog = catalog  # activity rows point at catalog items, so make sure they exist
        self.profiles = None  # set in main.py (Profile also depends on this service)

    def init_schema(self) -> None:
        self.db.executescript(
            """
            CREATE TABLE IF NOT EXISTS activity (
                id         {id},
                user_id    INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                kind       TEXT NOT NULL CHECK (kind IN ('top4', 'listen')),
                item_id    TEXT NOT NULL REFERENCES catalog_items(item_id),
                created_at TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS idx_activity_user ON activity (user_id, created_at);
            """
        )

    # ---- called directly by other services -------------------------------------------

    def record(self, conn: sqlite3.Connection, user_id: int, kind: str, item: dict, at: str | None = None) -> None:
        self.catalog.ensure_item(conn, item)
        conn.execute(
            "INSERT INTO activity (user_id, kind, item_id, created_at) VALUES (?, ?, ?, ?)",
            (user_id, kind, item["item_id"], at or utc_now()),
        )

    # ---- routes ------------------------------------------------------------------------

    def routes(self) -> APIRouter:
        api = APIRouter(prefix="/api/activity", tags=["activity"])

        listen_limit = self.auth.limited(120, 3600, "Too many plays recorded. Try again later.")

        @api.post("/listens", status_code=status.HTTP_204_NO_CONTENT)
        def record_listen(listen: ListenIn, user: CurrentUser = Depends(listen_limit)):
            """Called by the player when a logged-in user starts a preview."""
            now = datetime.now(timezone.utc)
            with self.db.connect() as conn:
                if self.profiles and not self.profiles.shares_listening(conn, user.id):
                    return  # listening sharing is off: don't collect it at all
                recent = conn.execute(
                    "SELECT 1 FROM activity WHERE user_id = ? AND kind = 'listen' AND item_id = ? AND created_at > ?",
                    (user.id, listen.item_id, (now - LISTEN_DEDUPE).isoformat()),
                ).fetchone()
                if not recent:
                    self.record(conn, user.id, "listen", listen.model_dump(), now.isoformat())

        return api
