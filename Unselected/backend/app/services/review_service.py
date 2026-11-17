from typing import Literal

from fastapi import APIRouter, Depends, Query, status
from pydantic import BaseModel, Field

from app.events import Event, EventType, utc_now
from app.security import CurrentUser
from app.services.base import Service, save_author

REVIEW_COLUMNS = "id, user_id, username, item_id, item_type, title, artist, artwork_url, rating, body, created_at"
# Reviews joined with this service's own copy of each author's profile picture.
REVIEW_SELECT = (
    "SELECT " + ", ".join("r." + c.strip() for c in REVIEW_COLUMNS.split(",")) + ", a.avatar_url "
    "FROM reviews r LEFT JOIN review_authors a ON a.user_id = r.user_id"
)


class ReviewIn(BaseModel):
    item_id: str = Field(min_length=1, max_length=64)
    item_type: Literal["album", "song"]
    title: str = Field(min_length=1, max_length=300)
    artist: str = Field(min_length=1, max_length=300)
    artwork_url: str | None = Field(default=None, max_length=500)
    release_date: str | None = Field(default=None, max_length=40)
    rating: int = Field(ge=1, le=5)
    body: str = Field(default="", max_length=2000)


class ReviewService(Service):
    name = "review"

    def init_schema(self) -> None:
        self.db.executescript(
            """
            CREATE TABLE IF NOT EXISTS reviews (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id     INTEGER NOT NULL,
                username    TEXT NOT NULL,
                item_id     TEXT NOT NULL,
                item_type   TEXT NOT NULL,
                title       TEXT NOT NULL,
                artist      TEXT NOT NULL,
                artwork_url TEXT,
                rating      INTEGER NOT NULL CHECK (rating BETWEEN 1 AND 5),
                body        TEXT NOT NULL DEFAULT '',
                created_at  TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS idx_reviews_item ON reviews (item_id, created_at);
            CREATE INDEX IF NOT EXISTS idx_reviews_user ON reviews (username, created_at);
            CREATE TABLE IF NOT EXISTS review_authors (
                user_id    INTEGER PRIMARY KEY,
                avatar_url TEXT,
                updated_at TEXT NOT NULL
            );
            """
        )

    def register_subscriptions(self) -> None:
        self.subscribe(EventType.PROFILE_UPDATED, self._on_profile_updated)

    async def _on_profile_updated(self, event: Event) -> None:
        save_author(self.db, "review_authors", event)

    def _query(self, sql: str, params: tuple) -> list[dict]:
        with self.db.connect() as conn:
            return [dict(r) for r in conn.execute(sql, params).fetchall()]

    def routes(self) -> APIRouter:
        api = APIRouter(prefix="/api/reviews", tags=["reviews"])

        @api.post("", status_code=status.HTTP_201_CREATED)
        async def submit_review(review: ReviewIn, user: CurrentUser = Depends(self.auth.required)):
            created_at = utc_now()
            body = review.body.strip()
            with self.db.connect() as conn:
                cur = conn.execute(
                    "INSERT INTO reviews (user_id, username, item_id, item_type, title, artist, artwork_url, rating, body, created_at) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (user.id, user.username, review.item_id, review.item_type, review.title, review.artist,
                     review.artwork_url, review.rating, body, created_at),
                )
                review_id = cur.lastrowid
                saved = dict(conn.execute(f"{REVIEW_SELECT} WHERE r.id = ?", (review_id,)).fetchone())

            # Respond as soon as the review is saved; catalog stats, profile counts and
            # follower feeds are updated asynchronously by the services that subscribe.
            await self.emit(
                EventType.REVIEW_SUBMITTED,
                {
                    "review_id": review_id,
                    "user_id": user.id,
                    "username": user.username,
                    "item_id": review.item_id,
                    "item_type": review.item_type,
                    "title": review.title,
                    "artist": review.artist,
                    "artwork_url": review.artwork_url,
                    "release_date": review.release_date,
                    "rating": review.rating,
                    "body": body,
                    "created_at": created_at,
                },
            )
            return saved

        @api.get("/recent")
        async def recent_reviews(limit: int = Query(30, ge=1, le=100)):
            return self._query(f"{REVIEW_SELECT} ORDER BY r.created_at DESC LIMIT ?", (limit,))

        @api.get("/item/{item_id}")
        async def item_reviews(item_id: str):
            return self._query(
                f"{REVIEW_SELECT} WHERE r.item_id = ? ORDER BY r.created_at DESC", (item_id,)
            )

        @api.get("/user/{username}")
        async def user_reviews(username: str):
            return self._query(
                f"{REVIEW_SELECT} WHERE r.username = ? COLLATE NOCASE ORDER BY r.created_at DESC",
                (username,),
            )

        return api
