import asyncio
import logging
import sqlite3
import time

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.responses import RedirectResponse
from pydantic import BaseModel

from app.db import utc_now
from app.security import CurrentUser, TokenSigner
from app.services.base import Service
from app.services.lastfm_client import PRIVATE_LISTENING, LastfmClient, LastfmError

log = logging.getLogger("replayd.lastfm")

STATE_PURPOSE = "lastfm-connect"
STATE_TTL_SECONDS = 600
CACHE_SECONDS = 60  # Last.fm asks apps to keep request rates reasonable
RECENT_LIMIT = 20
MAX_PARALLEL = 4


class ShareUpdate(BaseModel):
    share: bool


class LastfmService(Service):
    """Links Replayd accounts to Last.fm, so friends can see what each other are listening to, including
    on Spotify and other apps that scrobble to Last.fm.

    Owns `lastfm_links`. Listening data is not stored: it is fetched from Last.fm when a request needs it
    (a profile, or the friends activity feed) and cached in memory for a minute. The Friend service calls
    `listening_for` directly while it builds the activity feed.
    """

    name = "lastfm"

    def __init__(self, *args, client: LastfmClient, signer: TokenSigner, **kwargs):
        super().__init__(*args, **kwargs)
        self.client = client
        self.signer = signer
        self._cache: dict[str, tuple[float, list[dict] | None, str | None]] = {}

    def init_schema(self) -> None:
        self.db.executescript(
            """
            CREATE TABLE IF NOT EXISTS lastfm_links (
                user_id         INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
                lastfm_username TEXT NOT NULL,
                session_key     TEXT NOT NULL,
                share           INTEGER NOT NULL DEFAULT 1,
                connected_at    TEXT NOT NULL
            );
            """
        )

    # ---- listening data ----------------------------------------------------------------

    async def _recent(self, lastfm_username: str) -> tuple[list[dict] | None, str | None]:
        """A user's recent scrobbles, cached. Returns (tracks, error) where error is 'private' or 'unavailable'."""
        key = lastfm_username.lower()
        cached = self._cache.get(key)
        if cached and time.time() - cached[0] < CACHE_SECONDS:
            return cached[1], cached[2]
        try:
            tracks, error = await self.client.recent_tracks(lastfm_username, RECENT_LIMIT), None
        except LastfmError as exc:
            tracks, error = None, "private" if exc.code == PRIVATE_LISTENING else "unavailable"
            log.warning("Last.fm recent tracks for %s failed: %s", lastfm_username, exc)
        self._cache[key] = (time.time(), tracks, error)
        return tracks, error

    def _links(self, conn: sqlite3.Connection, user_ids: list[int], shared_only: bool) -> list[sqlite3.Row]:
        if not user_ids:
            return []
        placeholders = ",".join("?" * len(user_ids))
        return conn.execute(
            f"SELECT user_id, lastfm_username, share FROM lastfm_links WHERE user_id IN ({placeholders})"
            + (" AND share = 1" if shared_only else ""),
            user_ids,
        ).fetchall()

    async def listening_for(self, user_ids: list[int]) -> dict[int, list[dict]]:
        """Recent scrobbles for each of these users who linked Last.fm and share their listening.
        Called by the Friend service for the activity feed."""
        if not self.client.configured:
            return {}
        with self.db.read() as conn:
            links = self._links(conn, user_ids, shared_only=True)
        limiter = asyncio.Semaphore(MAX_PARALLEL)

        async def fetch(link):
            async with limiter:
                tracks, _ = await self._recent(link["lastfm_username"])
                return link["user_id"], tracks or []

        return dict(await asyncio.gather(*(fetch(link) for link in links)))

    @staticmethod
    def _are_friends(conn: sqlite3.Connection, a: int, b: int) -> bool:
        # A read of the Friend service's table; the shared database allows reads across services.
        return bool(
            conn.execute(
                "SELECT 1 FROM friendships WHERE status = 'accepted' AND user_low = ? AND user_high = ?",
                (min(a, b), max(a, b)),
            ).fetchone()
        )

    # ---- routes ------------------------------------------------------------------------

    def routes(self) -> APIRouter:
        api = APIRouter(prefix="/api/lastfm", tags=["lastfm"])

        def require_configured():
            if not self.client.configured:
                raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "Last.fm is not set up on this server")

        @api.get("/status")
        def lastfm_status(user: CurrentUser | None = Depends(self.auth.optional)):
            link = None
            if user:
                with self.db.read() as conn:
                    link = conn.execute("SELECT * FROM lastfm_links WHERE user_id = ?", (user.id,)).fetchone()
            return {
                "enabled": self.client.configured,
                "connected": link is not None,
                "username": link["lastfm_username"] if link else None,
                "share": bool(link["share"]) if link else True,
            }

        @api.post("/connect")
        def connect(request: Request, user: CurrentUser = Depends(self.auth.required)):
            require_configured()
            # The state ties Last.fm's redirect back to this Replayd user (the redirect has no login header).
            state = self.signer.sign_claims({"purpose": STATE_PURPOSE, "sub": user.id}, STATE_TTL_SECONDS)
            callback = f"{str(request.base_url).rstrip('/')}/api/lastfm/callback?state={state}"
            return {"url": self.client.auth_url(callback)}

        @api.get("/callback", include_in_schema=False)
        async def callback(state: str = "", token: str = ""):
            claims = self.signer.read_claims(state) if state else None
            if not claims or claims.get("purpose") != STATE_PURPOSE:
                return RedirectResponse("/settings?lastfm=invalid", status_code=303)
            if not token:
                return RedirectResponse("/settings?lastfm=denied", status_code=303)
            try:
                session = await self.client.get_session(token)
            except LastfmError as exc:
                log.warning("Last.fm sign-in failed: %s", exc)
                return RedirectResponse("/settings?lastfm=failed", status_code=303)
            with self.db.connect() as conn:
                conn.execute(
                    "INSERT INTO lastfm_links (user_id, lastfm_username, session_key, connected_at) VALUES (?, ?, ?, ?) "
                    "ON CONFLICT(user_id) DO UPDATE SET lastfm_username = excluded.lastfm_username, "
                    "session_key = excluded.session_key, connected_at = excluded.connected_at",
                    (int(claims["sub"]), session["name"], session["key"], utc_now()),
                )
            return RedirectResponse("/settings?lastfm=connected", status_code=303)

        @api.put("/me")
        def update_share(update: ShareUpdate, user: CurrentUser = Depends(self.auth.required)):
            with self.db.connect() as conn:
                if not conn.execute(
                    "UPDATE lastfm_links SET share = ? WHERE user_id = ?", (int(update.share), user.id)
                ).rowcount:
                    raise HTTPException(status.HTTP_409_CONFLICT, "Last.fm is not connected")
            return {"share": update.share}

        @api.delete("")
        def disconnect(user: CurrentUser = Depends(self.auth.required)):
            with self.db.connect() as conn:
                conn.execute("DELETE FROM lastfm_links WHERE user_id = ?", (user.id,))
            return {"connected": False}

        @api.get("/listening/{username}")
        async def listening(username: str, viewer: CurrentUser | None = Depends(self.auth.optional)):
            """What a user is listening to right now and recently. Visible to the user and their friends."""
            with self.db.read() as conn:
                owner = conn.execute(
                    "SELECT l.user_id, l.lastfm_username, l.share FROM lastfm_links l "
                    "JOIN users u ON u.id = l.user_id WHERE lower(u.username) = lower(?)",
                    (username,),
                ).fetchone()
                if owner is None or not self.client.configured:
                    return {"connected": False, "visible": False}
                is_self = viewer is not None and viewer.id == owner["user_id"]
                visible = is_self or (bool(owner["share"]) and viewer is not None and self._are_friends(conn, viewer.id, owner["user_id"]))
            if not visible:
                return {"connected": True, "visible": False}
            tracks, error = await self._recent(owner["lastfm_username"])
            tracks = tracks or []
            return {
                "connected": True,
                "visible": True,
                "lastfm_username": owner["lastfm_username"],
                "shared": bool(owner["share"]),
                "error": error,
                "now_playing": next((t for t in tracks if t["now_playing"]), None),
                "recent": [t for t in tracks if not t["now_playing"]],
            }

        return api
