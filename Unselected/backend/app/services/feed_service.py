from fastapi import APIRouter, Depends, Query

from app.events import Event, EventType
from app.security import CurrentUser
from app.services.base import Service, save_author

BACKFILL_LIMIT = 20


class FeedService(Service):
    """Builds each user's home feed from events alone. It keeps its own replica
    of the follow graph and of authored reviews instead of querying the
    Profile or Review services."""

    name = "feed"

    def init_schema(self) -> None:
        self.db.executescript(
            """
            CREATE TABLE IF NOT EXISTS feed_follow_graph (
                follower_id INTEGER NOT NULL,
                followee_id INTEGER NOT NULL,
                PRIMARY KEY (follower_id, followee_id)
            );
            CREATE TABLE IF NOT EXISTS feed_author_activity (
                review_id   INTEGER PRIMARY KEY,
                author_id   INTEGER NOT NULL,
                username    TEXT NOT NULL,
                item_id     TEXT NOT NULL,
                item_type   TEXT NOT NULL,
                title       TEXT NOT NULL,
                artist      TEXT NOT NULL,
                artwork_url TEXT,
                rating      INTEGER NOT NULL,
                body        TEXT NOT NULL,
                created_at  TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS feed_items (
                owner_id   INTEGER NOT NULL,
                review_id  INTEGER NOT NULL,
                author_id  INTEGER NOT NULL,
                created_at TEXT NOT NULL,
                PRIMARY KEY (owner_id, review_id)
            );
            CREATE INDEX IF NOT EXISTS idx_feed_items_owner ON feed_items (owner_id, created_at);
            CREATE TABLE IF NOT EXISTS feed_authors (
                user_id    INTEGER PRIMARY KEY,
                avatar_url TEXT,
                updated_at TEXT NOT NULL
            );
            """
        )

    def register_subscriptions(self) -> None:
        self.subscribe(EventType.REVIEW_SUBMITTED, self._on_review_submitted)
        self.subscribe(EventType.USER_FOLLOWED, self._on_user_followed)
        self.subscribe(EventType.USER_UNFOLLOWED, self._on_user_unfollowed)
        self.subscribe(EventType.PROFILE_UPDATED, self._on_profile_updated)

    async def _on_profile_updated(self, event: Event) -> None:
        save_author(self.db, "feed_authors", event)

    async def _on_review_submitted(self, event: Event) -> None:
        p = event.payload
        with self.db.connect() as conn:
            conn.execute(
                "INSERT OR IGNORE INTO feed_author_activity "
                "(review_id, author_id, username, item_id, item_type, title, artist, artwork_url, rating, body, created_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (p["review_id"], p["user_id"], p["username"], p["item_id"], p["item_type"], p["title"],
                 p["artist"], p.get("artwork_url"), p["rating"], p["body"], p["created_at"]),
            )
            followers = [
                r["follower_id"]
                for r in conn.execute(
                    "SELECT follower_id FROM feed_follow_graph WHERE followee_id = ?", (p["user_id"],)
                )
            ]
            conn.executemany(
                "INSERT OR IGNORE INTO feed_items (owner_id, review_id, author_id, created_at) VALUES (?, ?, ?, ?)",
                [(follower, p["review_id"], p["user_id"], p["created_at"]) for follower in followers],
            )

        await self.emit(
            EventType.ACTIVITY_CREATED,
            {
                "user_id": p["user_id"],
                "username": p["username"],
                "review_id": p["review_id"],
                "item_id": p["item_id"],
                "fanout": len(followers),
                "created_at": p["created_at"],
            },
        )

    async def _on_user_followed(self, event: Event) -> None:
        p = event.payload
        with self.db.connect() as conn:
            conn.execute(
                "INSERT OR IGNORE INTO feed_follow_graph (follower_id, followee_id) VALUES (?, ?)",
                (p["follower_id"], p["followee_id"]),
            )
            conn.execute(
                "INSERT OR IGNORE INTO feed_items (owner_id, review_id, author_id, created_at) "
                "SELECT ?, review_id, author_id, created_at FROM feed_author_activity "
                "WHERE author_id = ? ORDER BY created_at DESC LIMIT ?",
                (p["follower_id"], p["followee_id"], BACKFILL_LIMIT),
            )

    async def _on_user_unfollowed(self, event: Event) -> None:
        p = event.payload
        with self.db.connect() as conn:
            conn.execute(
                "DELETE FROM feed_follow_graph WHERE follower_id = ? AND followee_id = ?",
                (p["follower_id"], p["followee_id"]),
            )
            conn.execute(
                "DELETE FROM feed_items WHERE owner_id = ? AND author_id = ?", (p["follower_id"], p["followee_id"])
            )

    def routes(self) -> APIRouter:
        api = APIRouter(prefix="/api/feed", tags=["feed"])

        @api.get("")
        async def my_feed(limit: int = Query(50, ge=1, le=100), user: CurrentUser = Depends(self.auth.required)):
            with self.db.connect() as conn:
                rows = conn.execute(
                    "SELECT a.review_id AS id, a.author_id AS user_id, a.username, a.item_id, a.item_type, a.title, "
                    "a.artist, a.artwork_url, a.rating, a.body, a.created_at, u.avatar_url "
                    "FROM feed_items f JOIN feed_author_activity a ON a.review_id = f.review_id "
                    "LEFT JOIN feed_authors u ON u.user_id = a.author_id "
                    "WHERE f.owner_id = ? ORDER BY f.created_at DESC LIMIT ?",
                    (user.id, limit),
                ).fetchall()
            return [dict(r) for r in rows]

        return api
