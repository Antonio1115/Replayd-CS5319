import base64
import binascii
import json
import re
import sqlite3
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from pydantic import BaseModel, Field

from app.events import Event, EventType, utc_now
from app.security import CurrentUser
from app.services.base import Service

PROFILE_COLUMNS = (
    "user_id, username, display_name, bio, favorite_albums, followers_count, "
    "following_count, review_count, last_active_at, created_at"
)

MAX_AVATAR_BYTES = 512 * 1024
DATA_URL = re.compile(r"^data:(image/(?:png|jpeg|webp));base64,([A-Za-z0-9+/=\s]+)$")
MAGIC = {
    "image/png": lambda b: b.startswith(b"\x89PNG\r\n\x1a\n"),
    "image/jpeg": lambda b: b.startswith(b"\xff\xd8\xff"),
    "image/webp": lambda b: b[:4] == b"RIFF" and b[8:12] == b"WEBP",
}


class AvatarUpload(BaseModel):
    # A data URL. The frontend crops and resizes the photo before sending it.
    image: str = Field(max_length=MAX_AVATAR_BYTES * 4 // 3 + 100)


def decode_avatar(data_url: str) -> tuple[str, bytes]:
    match = DATA_URL.match(data_url)
    if not match:
        raise HTTPException(422, "Profile picture must be a PNG, JPEG, or WebP image")
    content_type, encoded = match.groups()
    try:
        data = base64.b64decode(encoded, validate=False)
    except binascii.Error:
        raise HTTPException(422, "Profile picture is not valid base64")
    if not data or len(data) > MAX_AVATAR_BYTES:
        raise HTTPException(422, "Profile picture must be smaller than 512 KB")
    if not MAGIC[content_type](data):
        raise HTTPException(422, "Profile picture content does not match its type")
    return content_type, data


def avatar_url(username: str, updated_at: str | None) -> str | None:
    if not updated_at:
        return None
    version = int(datetime.fromisoformat(updated_at).timestamp() * 1000)
    return f"/api/profiles/{username}/avatar?v={version}"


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
            CREATE TABLE IF NOT EXISTS profile_avatars (
                user_id      INTEGER PRIMARY KEY,
                content_type TEXT NOT NULL,
                data         BLOB NOT NULL,
                updated_at   TEXT NOT NULL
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

    @staticmethod
    def _avatar_urls(conn: sqlite3.Connection, rows: list[sqlite3.Row]) -> dict[int, str]:
        ids = [r["user_id"] for r in rows]
        if not ids:
            return {}
        found = conn.execute(
            f"SELECT user_id, updated_at FROM profile_avatars WHERE user_id IN ({','.join('?' * len(ids))})", ids
        ).fetchall()
        names = {r["user_id"]: r["username"] for r in rows}
        return {a["user_id"]: avatar_url(names[a["user_id"]], a["updated_at"]) for a in found}

    async def _publish_profile(self, user_id: int) -> dict:
        """Tell other services about a changed display name or picture so they can update their copies."""
        with self.db.connect() as conn:
            row = conn.execute(f"SELECT {PROFILE_COLUMNS} FROM profiles WHERE user_id = ?", (user_id,)).fetchone()
            url = self._avatar_urls(conn, [row]).get(user_id)
        payload = {
            "user_id": user_id,
            "username": row["username"],
            "display_name": row["display_name"],
            "avatar_url": url,
        }
        await self.emit(EventType.PROFILE_UPDATED, payload)
        return payload

    def _serialize(self, conn: sqlite3.Connection, row: sqlite3.Row, viewer: CurrentUser | None) -> dict:
        data = dict(row)
        data["favorite_albums"] = json.loads(data["favorite_albums"])
        data["avatar_url"] = self._avatar_urls(conn, [row]).get(row["user_id"])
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
        urls = self._avatar_urls(conn, rows)
        return [
            {**dict(r), "favorite_albums": json.loads(r["favorite_albums"]), "avatar_url": urls.get(r["user_id"])}
            for r in rows
        ]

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
                before = self._get_row(conn, user.username)
                conn.execute(
                    "UPDATE profiles SET display_name = ?, bio = ?, favorite_albums = ? WHERE user_id = ?",
                    (update.display_name.strip() or user.username, update.bio.strip(), json.dumps(favorites), user.id),
                )
                result = self._serialize(conn, self._get_row(conn, user.username), user)
            if result["display_name"] != before["display_name"]:
                await self._publish_profile(user.id)
            return result

        @api.put("/me/avatar")
        async def upload_avatar(upload: AvatarUpload, user: CurrentUser = Depends(self.auth.required)):
            content_type, data = decode_avatar(upload.image)
            with self.db.connect() as conn:
                self._get_row(conn, user.username)
                conn.execute(
                    "INSERT INTO profile_avatars (user_id, content_type, data, updated_at) VALUES (?, ?, ?, ?) "
                    "ON CONFLICT(user_id) DO UPDATE SET content_type = excluded.content_type, "
                    "data = excluded.data, updated_at = excluded.updated_at",
                    (user.id, content_type, data, utc_now()),
                )
            published = await self._publish_profile(user.id)
            return {"avatar_url": published["avatar_url"]}

        @api.delete("/me/avatar")
        async def delete_avatar(user: CurrentUser = Depends(self.auth.required)):
            with self.db.connect() as conn:
                removed = conn.execute("DELETE FROM profile_avatars WHERE user_id = ?", (user.id,)).rowcount
            if removed:
                await self._publish_profile(user.id)
            return {"avatar_url": None}

        @api.get("/{username}/avatar", include_in_schema=False)
        async def get_avatar(username: str):
            with self.db.connect() as conn:
                row = conn.execute(
                    "SELECT a.content_type, a.data FROM profile_avatars a JOIN profiles p ON p.user_id = a.user_id "
                    "WHERE p.username = ?",
                    (username,),
                ).fetchone()
            if row is None:
                raise HTTPException(status.HTTP_404_NOT_FOUND, "No profile picture")
            # URLs carry a version (?v=...), so a new upload gets a new URL and old ones can be cached forever.
            return Response(
                row["data"],
                media_type=row["content_type"],
                headers={"Cache-Control": "public, max-age=31536000, immutable"},
            )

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
