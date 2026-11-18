import base64
import binascii
import json
import re
import sqlite3
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from pydantic import BaseModel, Field

from app.db import utc_now
from app.security import CurrentUser
from app.services.base import Service

# Counts are computed from the shared follows and reviews tables when read,
# so there are no counters to keep in sync.
PROFILE_SELECT = """
SELECT p.user_id, p.username, p.display_name, p.bio, p.favorite_albums,
       (SELECT COUNT(*) FROM follows WHERE followee_id = p.user_id) AS followers_count,
       (SELECT COUNT(*) FROM follows WHERE follower_id = p.user_id) AS following_count,
       (SELECT COUNT(*) FROM reviews WHERE user_id = p.user_id)     AS review_count,
       (SELECT COUNT(*) FROM friendships
         WHERE status = 'accepted' AND p.user_id IN (user_low, user_high)) AS friends_count,
       p.last_active_at, p.created_at
FROM profiles p
"""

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

    def __init__(self, *args, activity=None, **kwargs):
        super().__init__(*args, **kwargs)
        # Direct dependency: adding an album to your Top 4 is recorded as friend activity.
        self.activity = activity

    def init_schema(self) -> None:
        self.db.executescript(
            """
            CREATE TABLE IF NOT EXISTS profiles (
                user_id         INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
                username        TEXT NOT NULL UNIQUE COLLATE NOCASE,
                display_name    TEXT NOT NULL DEFAULT '',
                bio             TEXT NOT NULL DEFAULT '',
                favorite_albums TEXT NOT NULL DEFAULT '[]',
                last_active_at  TEXT,
                created_at      TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS follows (
                follower_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                followee_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                created_at  TEXT NOT NULL,
                PRIMARY KEY (follower_id, followee_id),
                CHECK (follower_id <> followee_id)
            );
            CREATE INDEX IF NOT EXISTS idx_follows_followee ON follows (followee_id);
            CREATE TABLE IF NOT EXISTS profile_avatars (
                user_id      INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
                content_type TEXT NOT NULL,
                data         BLOB NOT NULL,
                updated_at   TEXT NOT NULL
            );
            """
        )

    # ---- called directly by other services -------------------------------------------

    def create_profile(self, conn: sqlite3.Connection, user_id: int, username: str, created_at: str) -> None:
        """Called by AuthService inside its sign-up transaction."""
        conn.execute(
            "INSERT INTO profiles (user_id, username, display_name, created_at) VALUES (?, ?, ?, ?)",
            (user_id, username, username, created_at),
        )

    def user_id(self, conn: sqlite3.Connection, username: str) -> int:
        """Id of the user with this username. Called by FriendService."""
        row = conn.execute("SELECT user_id FROM profiles WHERE username = ?", (username,)).fetchone()
        if row is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Profile not found")
        return row["user_id"]

    def touch_activity(self, conn: sqlite3.Connection, user_id: int, at: str) -> None:
        """Called by ReviewService inside its review transaction."""
        conn.execute("UPDATE profiles SET last_active_at = ? WHERE user_id = ?", (at, user_id))

    def avatar_urls(self, conn: sqlite3.Connection, user_ids: list[int]) -> dict[int, str]:
        """Current picture URL for each user. Called by ReviewService and FeedService
        when they build review lists, so there are no copies of profile data to update."""
        ids = sorted(set(user_ids))
        if not ids:
            return {}
        rows = conn.execute(
            "SELECT a.user_id, p.username, a.updated_at FROM profile_avatars a "
            f"JOIN profiles p ON p.user_id = a.user_id WHERE a.user_id IN ({','.join('?' * len(ids))})",
            ids,
        ).fetchall()
        return {r["user_id"]: avatar_url(r["username"], r["updated_at"]) for r in rows}

    # ---- helpers -----------------------------------------------------------------------

    def _get_row(self, conn: sqlite3.Connection, username: str) -> sqlite3.Row:
        row = conn.execute(f"{PROFILE_SELECT} WHERE p.username = ?", (username,)).fetchone()
        if row is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Profile not found")
        return row

    def _serialize(self, conn: sqlite3.Connection, row: sqlite3.Row, viewer: CurrentUser | None) -> dict:
        data = dict(row)
        data["favorite_albums"] = json.loads(data["favorite_albums"])
        data["avatar_url"] = self.avatar_urls(conn, [row["user_id"]]).get(row["user_id"])
        data["is_me"] = viewer is not None and viewer.id == row["user_id"]
        data["is_following"] = bool(
            viewer
            and conn.execute(
                "SELECT 1 FROM follows WHERE follower_id = ? AND followee_id = ?", (viewer.id, row["user_id"])
            ).fetchone()
        )
        data["friendship"] = self._friendship(conn, viewer, row["user_id"])
        return data

    @staticmethod
    def _friendship(conn: sqlite3.Connection, viewer: CurrentUser | None, other_id: int) -> str:
        """The viewer's friendship with this user: 'friends', 'outgoing' (request sent), 'incoming'
        (request received) or 'none'. A read of the Friend service's table, which the shared database allows."""
        if viewer is None or viewer.id == other_id:
            return "none"
        row = conn.execute(
            "SELECT status, requested_by FROM friendships WHERE user_low = ? AND user_high = ?",
            (min(viewer.id, other_id), max(viewer.id, other_id)),
        ).fetchone()
        if row is None:
            return "none"
        if row["status"] == "accepted":
            return "friends"
        return "outgoing" if row["requested_by"] == viewer.id else "incoming"

    def _list(self, conn: sqlite3.Connection, sql: str, params: tuple) -> list[dict]:
        rows = conn.execute(sql, params).fetchall()
        urls = self.avatar_urls(conn, [r["user_id"] for r in rows])
        return [
            {**dict(r), "favorite_albums": json.loads(r["favorite_albums"]), "avatar_url": urls.get(r["user_id"])}
            for r in rows
        ]

    def routes(self) -> APIRouter:
        api = APIRouter(prefix="/api/profiles", tags=["profiles"])

        @api.get("")
        def list_profiles(q: str = Query("", max_length=40)):
            pattern = f"%{q.strip()}%"
            with self.db.read() as conn:
                return self._list(
                    conn,
                    f"{PROFILE_SELECT} WHERE p.username LIKE ? OR p.display_name LIKE ? "
                    "ORDER BY followers_count DESC, p.username LIMIT 20",
                    (pattern, pattern),
                )

        @api.put("/me")
        def update_me(update: ProfileUpdate, user: CurrentUser = Depends(self.auth.required)):
            favorites = [f.model_dump() for f in update.favorite_albums]
            if len({f["item_id"] for f in favorites}) != len(favorites):
                raise HTTPException(422, "Favorite albums must be unique")
            with self.db.connect() as conn:
                before = self._get_row(conn, user.username)
                old_ids = {f["item_id"] for f in json.loads(before["favorite_albums"])}
                if self.activity:
                    # Same transaction: the new Top 4 and the friend activity it creates commit together.
                    for favorite in favorites:
                        if favorite["item_id"] not in old_ids:
                            self.activity.record(conn, user.id, "top4", {**favorite, "item_type": "album"})
                conn.execute(
                    "UPDATE profiles SET display_name = ?, bio = ?, favorite_albums = ? WHERE user_id = ?",
                    (update.display_name.strip() or user.username, update.bio.strip(), json.dumps(favorites), user.id),
                )
                # Nothing else to notify: other services read names and pictures from these tables.
                return self._serialize(conn, self._get_row(conn, user.username), user)

        @api.put("/me/avatar")
        def upload_avatar(upload: AvatarUpload, user: CurrentUser = Depends(self.auth.required)):
            content_type, data = decode_avatar(upload.image)
            with self.db.connect() as conn:
                self._get_row(conn, user.username)
                conn.execute(
                    "INSERT INTO profile_avatars (user_id, content_type, data, updated_at) VALUES (?, ?, ?, ?) "
                    "ON CONFLICT(user_id) DO UPDATE SET content_type = excluded.content_type, "
                    "data = excluded.data, updated_at = excluded.updated_at",
                    (user.id, content_type, data, utc_now()),
                )
                return {"avatar_url": self.avatar_urls(conn, [user.id]).get(user.id)}

        @api.delete("/me/avatar")
        def delete_avatar(user: CurrentUser = Depends(self.auth.required)):
            with self.db.connect() as conn:
                conn.execute("DELETE FROM profile_avatars WHERE user_id = ?", (user.id,))
            return {"avatar_url": None}

        @api.get("/{username}/avatar", include_in_schema=False)
        def get_avatar(username: str):
            with self.db.read() as conn:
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
        def get_profile(username: str, viewer: CurrentUser | None = Depends(self.auth.optional)):
            with self.db.read() as conn:
                return self._serialize(conn, self._get_row(conn, username), viewer)

        @api.get("/{username}/followers")
        def followers(username: str):
            with self.db.read() as conn:
                target = self._get_row(conn, username)
                return self._list(
                    conn,
                    f"{PROFILE_SELECT} JOIN follows f ON p.user_id = f.follower_id "
                    "WHERE f.followee_id = ? ORDER BY f.created_at DESC",
                    (target["user_id"],),
                )

        @api.get("/{username}/following")
        def following(username: str):
            with self.db.read() as conn:
                target = self._get_row(conn, username)
                return self._list(
                    conn,
                    f"{PROFILE_SELECT} JOIN follows f ON p.user_id = f.followee_id "
                    "WHERE f.follower_id = ? ORDER BY f.created_at DESC",
                    (target["user_id"],),
                )

        @api.post("/{username}/follow")
        def follow(username: str, user: CurrentUser = Depends(self.auth.required)):
            with self.db.connect() as conn:
                target = self._get_row(conn, username)
                if target["user_id"] == user.id:
                    raise HTTPException(400, "You cannot follow yourself")
                conn.execute(
                    "INSERT OR IGNORE INTO follows (follower_id, followee_id, created_at) VALUES (?, ?, ?)",
                    (user.id, target["user_id"], utc_now()),
                )
                # The follower's feed is a query over follows + reviews, so it is up to date immediately.
                return self._serialize(conn, self._get_row(conn, username), user)

        @api.delete("/{username}/follow")
        def unfollow(username: str, user: CurrentUser = Depends(self.auth.required)):
            with self.db.connect() as conn:
                target = self._get_row(conn, username)
                conn.execute(
                    "DELETE FROM follows WHERE follower_id = ? AND followee_id = ?", (user.id, target["user_id"])
                )
                return self._serialize(conn, self._get_row(conn, username), user)

        return api
