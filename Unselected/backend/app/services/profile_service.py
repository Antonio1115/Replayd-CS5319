import json
import sqlite3

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field

from app.events import Event, EventType, utc_now
from app.security import CurrentUser
from app.services.base import Service

PROFILE_COLUMNS = (
    "user_id, username, display_name, bio, favorite_albums, followers_count, "
    "following_count, review_count, last_active_at, created_at"
)


class FavoriteAlbum(BaseModel):
    item_id: str = Field(max_length=64)
    title: str = Field(max_length=300)
    artist: str = Field(max_length=300)
    artwork_url: str | None = Field(default=None, max_length=500)


class ProfileUpdate(BaseModel):
    display_name: str = Field(default="", max_length=40)
    bio: str = Field(default="", max_length=280)
    favorite_albums: list[FavoriteAlbum] = Field(default_factory=list, max_length=4)


class ProfileService(Service):
    name = "profile"

    def init_schema(self) -> None:
        self.db.executescript(
            """
            CREATE TABLE IF NOT EXISTS profiles (
                user_id         INTEGER PRIMARY KEY,
                username        TEXT NOT NULL UNIQUE COLLATE NOCASE,
                display_name    TEXT NOT NULL DEFAULT '',
                bio             TEXT NOT NULL DEFAULT '',
                favorite_albums TEXT NOT NULL DEFAULT '[]',
                followers_count INTEGER NOT NULL DEFAULT 0,
                following_count INTEGER NOT NULL DEFAULT 0,
                review_count    INTEGER NOT NULL DEFAULT 0,
                last_active_at  TEXT,
                created_at      TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS follows (
                follower_id INTEGER NOT NULL,
                followee_id INTEGER NOT NULL,
                created_at  TEXT NOT NULL,
                PRIMARY KEY (follower_id, followee_id)
            );
            """
        )

    def register_subscriptions(self) -> None:
        self.subscribe(EventType.USER_REGISTERED, self._on_user_registered)
        self.subscribe(EventType.REVIEW_SUBMITTED, self._on_review_submitted)
        self.subscribe(EventType.ACTIVITY_CREATED, self._on_activity_created)

    async def _on_user_registered(self, event: Event) -> None:
        p = event.payload
        with self.db.connect() as conn:
            conn.execute(
                "INSERT OR IGNORE INTO profiles (user_id, username, display_name, created_at) VALUES (?, ?, ?, ?)",
                (p["user_id"], p["username"], p["username"], p["created_at"]),
            )

    async def _on_review_submitted(self, event: Event) -> None:
        with self.db.connect() as conn:
            conn.execute(
                "UPDATE profiles SET review_count = review_count + 1 WHERE user_id = ?", (event.payload["user_id"],)
            )

    async def _on_activity_created(self, event: Event) -> None:
        with self.db.connect() as conn:
            conn.execute(
                "UPDATE profiles SET last_active_at = ? WHERE user_id = ?",
                (event.payload["created_at"], event.payload["user_id"]),
            )

    def _get_row(self, conn: sqlite3.Connection, username: str) -> sqlite3.Row:
        row = conn.execute(f"SELECT {PROFILE_COLUMNS} FROM profiles WHERE username = ?", (username,)).fetchone()
        if row is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Profile not found")
        return row

    def _serialize(self, conn: sqlite3.Connection, row: sqlite3.Row, viewer: CurrentUser | None) -> dict:
        data = dict(row)
        data["favorite_albums"] = json.loads(data["favorite_albums"])
        data["is_me"] = viewer is not None and viewer.id == row["user_id"]
        data["is_following"] = bool(
            viewer
            and conn.execute(
                "SELECT 1 FROM follows WHERE follower_id = ? AND followee_id = ?", (viewer.id, row["user_id"])
            ).fetchone()
        )
        return data

    def _list(self, conn: sqlite3.Connection, sql: str, params: tuple) -> list[dict]:
        rows = conn.execute(sql, params).fetchall()
        return [{**dict(r), "favorite_albums": json.loads(r["favorite_albums"])} for r in rows]

    def routes(self) -> APIRouter:
        api = APIRouter(prefix="/api/profiles", tags=["profiles"])

        @api.get("")
        async def list_profiles(q: str = Query("", max_length=40)):
            pattern = f"%{q.strip()}%"
            with self.db.connect() as conn:
                return self._list(
                    conn,
                    f"SELECT {PROFILE_COLUMNS} FROM profiles WHERE username LIKE ? OR display_name LIKE ? "
                    "ORDER BY followers_count DESC, username LIMIT 20",
                    (pattern, pattern),
                )

        @api.put("/me")
        async def update_me(update: ProfileUpdate, user: CurrentUser = Depends(self.auth.required)):
            favorites = [f.model_dump() for f in update.favorite_albums]
            if len({f["item_id"] for f in favorites}) != len(favorites):
                raise HTTPException(422, "Favorite albums must be unique")
            with self.db.connect() as conn:
                cur = conn.execute(
                    "UPDATE profiles SET display_name = ?, bio = ?, favorite_albums = ? WHERE user_id = ?",
                    (update.display_name.strip() or user.username, update.bio.strip(), json.dumps(favorites), user.id),
                )
                if cur.rowcount == 0:
                    raise HTTPException(status.HTTP_404_NOT_FOUND, "Profile not found")
                return self._serialize(conn, self._get_row(conn, user.username), user)

        @api.get("/{username}")
        async def get_profile(username: str, viewer: CurrentUser | None = Depends(self.auth.optional)):
            with self.db.connect() as conn:
                return self._serialize(conn, self._get_row(conn, username), viewer)

        @api.get("/{username}/followers")
        async def followers(username: str):
            with self.db.connect() as conn:
                target = self._get_row(conn, username)
                return self._list(
                    conn,
                    f"SELECT {', '.join('p.' + c.strip() for c in PROFILE_COLUMNS.split(','))} FROM follows f "
                    "JOIN profiles p ON p.user_id = f.follower_id WHERE f.followee_id = ? ORDER BY f.created_at DESC",
                    (target["user_id"],),
                )

        @api.get("/{username}/following")
        async def following(username: str):
            with self.db.connect() as conn:
                target = self._get_row(conn, username)
                return self._list(
                    conn,
                    f"SELECT {', '.join('p.' + c.strip() for c in PROFILE_COLUMNS.split(','))} FROM follows f "
                    "JOIN profiles p ON p.user_id = f.followee_id WHERE f.follower_id = ? ORDER BY f.created_at DESC",
                    (target["user_id"],),
                )

        @api.post("/{username}/follow")
        async def follow(username: str, user: CurrentUser = Depends(self.auth.required)):
            with self.db.connect() as conn:
                target = self._get_row(conn, username)
                if target["user_id"] == user.id:
                    raise HTTPException(400, "You cannot follow yourself")
                cur = conn.execute(
                    "INSERT OR IGNORE INTO follows (follower_id, followee_id, created_at) VALUES (?, ?, ?)",
                    (user.id, target["user_id"], utc_now()),
                )
                created = cur.rowcount == 1
                if created:
                    conn.execute(
                        "UPDATE profiles SET followers_count = followers_count + 1 WHERE user_id = ?",
                        (target["user_id"],),
                    )
                    conn.execute(
                        "UPDATE profiles SET following_count = following_count + 1 WHERE user_id = ?", (user.id,)
                    )
                result = self._serialize(conn, self._get_row(conn, username), user)
            if created:
                await self.emit(
                    EventType.USER_FOLLOWED,
                    {
                        "follower_id": user.id,
                        "follower_username": user.username,
                        "followee_id": target["user_id"],
                        "followee_username": target["username"],
                    },
                )
            return result

        @api.delete("/{username}/follow")
        async def unfollow(username: str, user: CurrentUser = Depends(self.auth.required)):
            with self.db.connect() as conn:
                target = self._get_row(conn, username)
                cur = conn.execute(
                    "DELETE FROM follows WHERE follower_id = ? AND followee_id = ?", (user.id, target["user_id"])
                )
                removed = cur.rowcount == 1
                if removed:
                    conn.execute(
                        "UPDATE profiles SET followers_count = MAX(followers_count - 1, 0) WHERE user_id = ?",
                        (target["user_id"],),
                    )
                    conn.execute(
                        "UPDATE profiles SET following_count = MAX(following_count - 1, 0) WHERE user_id = ?",
                        (user.id,),
                    )
                result = self._serialize(conn, self._get_row(conn, username), user)
            if removed:
                await self.emit(
                    EventType.USER_UNFOLLOWED,
                    {"follower_id": user.id, "followee_id": target["user_id"]},
                )
            return result

        return api
