import sqlite3
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, status

from app.db import utc_now
from app.security import CurrentUser
from app.services.base import Service
from app.services.lastfm_service import LastfmService
from app.services.profile_service import ProfileService

SCROBBLES_PER_FRIEND = 10  # so one heavy listener doesn't fill the whole feed

# Friendships are mutual: one row per pair of users, stored with the smaller id first so a pair can
# only appear once. A row is "pending" until the other person accepts. Declining, cancelling and
# unfriending all delete the row.
FRIENDSHIPS_SCHEMA = """
CREATE TABLE IF NOT EXISTS friendships (
    user_low     INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    user_high    INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    requested_by INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    status       TEXT NOT NULL CHECK (status IN ('pending', 'accepted')),
    created_at   TEXT NOT NULL,
    accepted_at  TEXT,
    PRIMARY KEY (user_low, user_high),
    CHECK (user_low < user_high)
);
CREATE INDEX IF NOT EXISTS idx_friendships_high ON friendships (user_high);
"""

# Everyone who is an accepted friend of :me.
FRIEND_IDS = """
SELECT CASE WHEN user_low = :me THEN user_high ELSE user_low END
FROM friendships WHERE status = 'accepted' AND :me IN (user_low, user_high)
"""

# The activity feed: friends' reviews (from the reviews table) and their other activity (Top 4
# additions and played previews, from the activity table), newest first. Built per request, so a
# new review or listen shows up for friends on their next request.
ACTIVITY_FEED = f"""
SELECT * FROM (
    SELECT 'review' AS kind, r.id, r.user_id, u.username, r.item_id, c.item_type, c.title, c.artist,
           c.album_title, c.artwork_url, r.rating, r.body, r.created_at
    FROM reviews r JOIN users u ON u.id = r.user_id JOIN catalog_items c ON c.item_id = r.item_id
    WHERE r.user_id IN ({FRIEND_IDS}) AND r.hidden_at IS NULL AND u.suspended_at IS NULL
    UNION ALL
    SELECT a.kind, a.id, a.user_id, u.username, a.item_id, c.item_type, c.title, c.artist,
           c.album_title, c.artwork_url, NULL, NULL, a.created_at
    FROM activity a JOIN users u ON u.id = a.user_id JOIN catalog_items c ON c.item_id = a.item_id
    JOIN profiles ap ON ap.user_id = a.user_id
    WHERE a.user_id IN ({FRIEND_IDS}) AND (a.kind <> 'listen' OR ap.share_listening = 1) AND u.suspended_at IS NULL
) AS feed
ORDER BY created_at DESC LIMIT :limit
"""


def pair(a: int, b: int) -> tuple[int, int]:
    return (a, b) if a < b else (b, a)


def friendship_status(conn: sqlite3.Connection, viewer_id: int, other_id: int) -> str:
    """'friends', 'outgoing' (viewer sent a request), 'incoming' (viewer received one), or 'none'."""
    row = conn.execute(
        "SELECT status, requested_by FROM friendships WHERE user_low = ? AND user_high = ?", pair(viewer_id, other_id)
    ).fetchone()
    if row is None:
        return "none"
    if row["status"] == "accepted":
        return "friends"
    return "outgoing" if row["requested_by"] == viewer_id else "incoming"


class FriendService(Service):
    name = "friends"

    def __init__(self, *args, profiles: ProfileService, lastfm: LastfmService | None = None, **kwargs):
        super().__init__(*args, **kwargs)
        self.profiles = profiles  # looks up users and their pictures
        self.lastfm = lastfm  # friends' listening from Last.fm (Spotify and other apps)

    def init_schema(self) -> None:
        self.db.executescript(FRIENDSHIPS_SCHEMA)

    def _target(self, conn: sqlite3.Connection, username: str, user: CurrentUser) -> int:
        target_id = self.profiles.user_id(conn, username)
        if target_id == user.id:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "You can't add yourself as a friend")
        return target_id

    def _people(self, conn: sqlite3.Connection, rows: list[sqlite3.Row]) -> list[dict]:
        urls = self.profiles.avatar_urls(conn, [r["user_id"] for r in rows])
        return [{**dict(r), "avatar_url": urls.get(r["user_id"])} for r in rows]

    def _list(self, conn: sqlite3.Connection, me: int, where: str) -> list[dict]:
        rows = conn.execute(
            "SELECT p.user_id, p.username, p.display_name, f.created_at, f.accepted_at FROM friendships f "
            "JOIN profiles p ON p.user_id = CASE WHEN f.user_low = :me THEN f.user_high ELSE f.user_low END "
            f"WHERE :me IN (f.user_low, f.user_high) AND {where} ORDER BY COALESCE(f.accepted_at, f.created_at) DESC",
            {"me": me},
        ).fetchall()
        return self._people(conn, rows)

    def routes(self) -> APIRouter:
        api = APIRouter(prefix="/api/friends", tags=["friends"])

        @api.get("")
        def my_friends(user: CurrentUser = Depends(self.auth.required)):
            with self.db.read() as conn:
                return self._list(conn, user.id, "f.status = 'accepted'")

        @api.get("/requests")
        def requests(user: CurrentUser = Depends(self.auth.required)):
            with self.db.read() as conn:
                return {
                    "incoming": self._list(conn, user.id, "f.status = 'pending' AND f.requested_by <> :me"),
                    "outgoing": self._list(conn, user.id, "f.status = 'pending' AND f.requested_by = :me"),
                }

        @api.get("/activity")
        async def activity(limit: int = Query(50, ge=1, le=100), user: CurrentUser = Depends(self.auth.required)):
            with self.db.read() as conn:
                items = self._people(conn, conn.execute(ACTIVITY_FEED, {"me": user.id, "limit": limit}).fetchall())
                friends = conn.execute(
                    f"SELECT p.user_id, p.username FROM profiles p JOIN users u ON u.id = p.user_id "
                    f"WHERE p.user_id IN ({FRIEND_IDS}) AND u.suspended_at IS NULL",
                    {"me": user.id},
                ).fetchall()
                urls = self.profiles.avatar_urls(conn, [f["user_id"] for f in friends])
            if self.lastfm and friends:
                # Direct call: fetch friends' Last.fm listening while building this response.
                names = {f["user_id"]: f["username"] for f in friends}
                now = datetime.now(timezone.utc).isoformat()
                for user_id, tracks in (await self.lastfm.listening_for(list(names))).items():
                    played = [t for t in tracks if not t["now_playing"]][:SCROBBLES_PER_FRIEND]
                    playing = [t for t in tracks if t["now_playing"]][:1]
                    for t in playing + played:
                        items.append(
                            {
                                "kind": "now_playing" if t["now_playing"] else "scrobble",
                                "id": f"{user_id}-{t['played_at'] or 'now'}",
                                "user_id": user_id,
                                "username": names[user_id],
                                "avatar_url": urls.get(user_id),
                                "item_id": None,
                                "item_type": "song",
                                "title": t["title"],
                                "artist": t["artist"],
                                "album_title": t["album"],
                                "artwork_url": t["artwork_url"],
                                "url": t["url"],
                                "rating": None,
                                "body": None,
                                "created_at": t["played_at"] or now,
                            }
                        )
            items.sort(key=lambda a: a["created_at"], reverse=True)
            return items[:limit]

        request_limit = self.auth.limited(30, 3600, "You've sent a lot of friend requests. Try again later.")

        @api.post("/{username}")
        def add_friend(username: str, user: CurrentUser = Depends(request_limit)):
            """Send a friend request. If they already sent you one, this accepts it instead."""
            with self.db.connect() as conn:
                target = self._target(conn, username, user)
                current = friendship_status(conn, user.id, target)
                if current == "incoming":
                    conn.execute(
                        "UPDATE friendships SET status = 'accepted', accepted_at = ? WHERE user_low = ? AND user_high = ?",
                        (utc_now(), *pair(user.id, target)),
                    )
                elif current == "none":
                    conn.execute(
                        "INSERT INTO friendships (user_low, user_high, requested_by, status, created_at) "
                        "VALUES (?, ?, ?, 'pending', ?)",
                        (*pair(user.id, target), user.id, utc_now()),
                    )
                return {"status": friendship_status(conn, user.id, target)}

        @api.post("/{username}/accept")
        def accept(username: str, user: CurrentUser = Depends(self.auth.required)):
            with self.db.connect() as conn:
                target = self._target(conn, username, user)
                if friendship_status(conn, user.id, target) != "incoming":
                    raise HTTPException(status.HTTP_409_CONFLICT, "There is no friend request from this user")
                conn.execute(
                    "UPDATE friendships SET status = 'accepted', accepted_at = ? WHERE user_low = ? AND user_high = ?",
                    (utc_now(), *pair(user.id, target)),
                )
                return {"status": "friends"}

        @api.delete("/{username}")
        def remove(username: str, user: CurrentUser = Depends(self.auth.required)):
            """Unfriend, cancel a request you sent, or decline one you received."""
            with self.db.connect() as conn:
                target = self._target(conn, username, user)
                conn.execute("DELETE FROM friendships WHERE user_low = ? AND user_high = ?", pair(user.id, target))
                return {"status": "none"}

        return api
