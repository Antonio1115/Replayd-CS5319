import sqlite3
from typing import Literal

from fastapi import APIRouter, Depends, Query, status
from pydantic import BaseModel, Field

from app.db import utc_now
from app.security import CurrentUser
from app.services.base import Service
from app.services.catalog_service import CatalogService
from app.services.privacy import viewer_params, visible_author_sql
from app.services.profile_service import ProfileService

# Reviews joined with the shared users and catalog tables, so names and titles are always current.
REVIEW_SELECT = """
SELECT r.id, r.user_id, u.username, r.item_id, c.item_type, c.title, c.artist, c.artwork_url,
       r.rating, r.body, r.created_at
FROM reviews r
JOIN users u ON u.id = r.user_id
JOIN catalog_items c ON c.item_id = r.item_id
"""


class ReviewIn(BaseModel):
    item_id: str = Field(min_length=1, max_length=64)
    item_type: Literal["album", "song"]
    title: str = Field(min_length=1, max_length=300)
    artist: str = Field(min_length=1, max_length=300)
    artwork_url: str | None = Field(default=None, max_length=500)
    release_date: str | None = Field(default=None, max_length=40)
    rating: int = Field(ge=1, le=5)
    body: str = Field(default="", max_length=2000)


def with_avatars(profiles: ProfileService, conn: sqlite3.Connection, rows: list[sqlite3.Row]) -> list[dict]:
    """Add each author's current picture URL to a list of review rows."""
    urls = profiles.avatar_urls(conn, [r["user_id"] for r in rows])
    return [{**dict(r), "avatar_url": urls.get(r["user_id"])} for r in rows]


class ReviewService(Service):
    name = "review"

    def __init__(self, *args, catalog: CatalogService, profiles: ProfileService, **kwargs):
        super().__init__(*args, **kwargs)
        # Direct dependencies: a review updates catalog stats and the author's profile itself.
        self.catalog = catalog
        self.profiles = profiles

    def init_schema(self) -> None:
        self.db.executescript(
            """
            CREATE TABLE IF NOT EXISTS reviews (
                id          {id},
                user_id     INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                item_id     TEXT NOT NULL REFERENCES catalog_items(item_id),
                rating      INTEGER NOT NULL CHECK (rating BETWEEN 1 AND 5),
                body        TEXT NOT NULL DEFAULT '',
                created_at  TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS idx_reviews_item ON reviews (item_id, created_at);
            CREATE INDEX IF NOT EXISTS idx_reviews_user ON reviews (user_id, created_at);
            CREATE INDEX IF NOT EXISTS idx_reviews_created ON reviews (created_at);
            """
        )

    def submit(self, user: CurrentUser, review: ReviewIn) -> dict:
        """Save a review and do all of its side effects before responding.
        Everything commits together, so the reviewer and every later reader
        see the new average, review count and feed entry at once."""
        created_at = utc_now()
        with self.db.connect() as conn:
            self.catalog.ensure_item(conn, review.model_dump())
            review_id = conn.execute(
                "INSERT INTO reviews (user_id, item_id, rating, body, created_at) VALUES (?, ?, ?, ?, ?) RETURNING id",
                (user.id, review.item_id, review.rating, review.body.strip(), created_at),
            ).fetchone()["id"]
            self.catalog.record_rating(conn, review.item_id, review.rating)
            self.profiles.touch_activity(conn, user.id, created_at)
            # Followers' feeds need no update: the feed is a query over follows + reviews.
            row = conn.execute(f"{REVIEW_SELECT} WHERE r.id = ?", (review_id,)).fetchone()
            return with_avatars(self.profiles, conn, [row])[0]

    def _query(self, sql: str, params: tuple) -> list[dict]:
        with self.db.read() as conn:
            return with_avatars(self.profiles, conn, conn.execute(sql, params).fetchall())

    def routes(self) -> APIRouter:
        api = APIRouter(prefix="/api/reviews", tags=["reviews"])

        @api.post("", status_code=status.HTTP_201_CREATED)
        def submit_review(review: ReviewIn, user: CurrentUser = Depends(self.auth.required)):
            return self.submit(user, review)

        visible = visible_author_sql("r.user_id")

        @api.get("/recent")
        def recent_reviews(
            limit: int = Query(30, ge=1, le=100), viewer: CurrentUser | None = Depends(self.auth.optional)
        ):
            return self._query(
                f"{REVIEW_SELECT} WHERE {visible} ORDER BY r.created_at DESC LIMIT ?", (*viewer_params(viewer), limit)
            )

        @api.get("/item/{item_id}")
        def item_reviews(item_id: str, viewer: CurrentUser | None = Depends(self.auth.optional)):
            return self._query(
                f"{REVIEW_SELECT} WHERE r.item_id = ? AND {visible} ORDER BY r.created_at DESC",
                (item_id, *viewer_params(viewer)),
            )

        @api.get("/user/{username}")
        def user_reviews(username: str, viewer: CurrentUser | None = Depends(self.auth.optional)):
            return self._query(
                f"{REVIEW_SELECT} WHERE lower(u.username) = lower(?) AND {visible} ORDER BY r.created_at DESC",
                (username, *viewer_params(viewer)),
            )

        return api
