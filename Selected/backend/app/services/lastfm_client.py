import hashlib
from datetime import datetime, timezone
from typing import Any
from urllib.parse import urlencode

import httpx

from app.config import LASTFM_API_URL

AUTH_URL = "https://www.last.fm/api/auth/"
# Last.fm returns this grey star image when it has no artwork for a track.
PLACEHOLDER_IMAGE = "2a96cbd8b46e442fc41c2b86b821562f"
PRIVATE_LISTENING = 17  # "Login: User required to be logged in": recent listening is hidden


class LastfmError(Exception):
    def __init__(self, message: str, code: int | None = None):
        super().__init__(message)
        self.code = code


def _text(value: Any) -> str | None:
    if isinstance(value, dict):
        value = value.get("#text")
    return value or None


def normalize_scrobble(track: dict[str, Any]) -> dict[str, Any] | None:
    """Map a user.getRecentTracks entry to {title, artist, album, artwork_url, url, played_at, now_playing}."""
    title, artist = _text(track.get("name")), _text(track.get("artist"))
    if not title or not artist:
        return None
    images = [i for i in track.get("image") or [] if _text(i) and PLACEHOLDER_IMAGE not in _text(i)]
    now_playing = (track.get("@attr") or {}).get("nowplaying") == "true"
    uts = (track.get("date") or {}).get("uts")
    played_at = datetime.fromtimestamp(int(uts), timezone.utc).isoformat() if uts else None
    return {
        "title": title,
        "artist": artist,
        "album": _text(track.get("album")),
        "artwork_url": _text(images[-1]) if images else None,
        "url": track.get("url"),
        "played_at": played_at,
        "now_playing": now_playing,
    }


class LastfmClient:
    """Minimal Last.fm API client: web sign-in and reading a user's recent scrobbles."""

    def __init__(self, api_key: str, shared_secret: str, api_url: str = LASTFM_API_URL, timeout: float = 8.0):
        self.api_key = api_key
        self.shared_secret = shared_secret
        self._api_url = api_url
        self._timeout = timeout
        self._client: httpx.AsyncClient | None = None

    @property
    def configured(self) -> bool:
        return bool(self.api_key and self.shared_secret)

    def _http(self) -> httpx.AsyncClient:
        if self._client is None:
            self._client = httpx.AsyncClient(timeout=self._timeout)
        return self._client

    def auth_url(self, callback_url: str) -> str:
        """Last.fm's page where the user approves Replayd. Last.fm then sends them to callback_url
        with a `token` query parameter added."""
        return f"{AUTH_URL}?{urlencode({'api_key': self.api_key, 'cb': callback_url})}"

    def sign(self, params: dict[str, str]) -> str:
        """api_sig: every parameter except format/callback, sorted by name, as name+value pairs,
        followed by the shared secret, then md5."""
        raw = "".join(f"{k}{v}" for k, v in sorted(params.items()) if k not in ("format", "callback"))
        return hashlib.md5((raw + self.shared_secret).encode("utf-8")).hexdigest()

    async def _call(self, params: dict[str, str], signed: bool = False) -> dict[str, Any]:
        params = {**params, "api_key": self.api_key}
        if signed:
            params["api_sig"] = self.sign(params)
        try:
            response = await self._http().get(self._api_url, params={**params, "format": "json"})
            data = response.json()
        except (httpx.HTTPError, ValueError) as exc:
            raise LastfmError(f"Last.fm is unreachable ({type(exc).__name__})") from exc
        if "error" in data:
            raise LastfmError(data.get("message", "Last.fm error"), data.get("error"))
        return data

    async def get_session(self, token: str) -> dict[str, str]:
        """Exchange the one-time token from the sign-in redirect for {name, key}."""
        data = await self._call({"method": "auth.getSession", "token": token}, signed=True)
        session = data.get("session") or {}
        if not session.get("name"):
            raise LastfmError("Last.fm did not return a session")
        return {"name": session["name"], "key": session.get("key", "")}

    async def recent_tracks(self, username: str, limit: int = 20) -> list[dict[str, Any]]:
        data = await self._call({"method": "user.getRecentTracks", "user": username, "limit": str(limit)})
        tracks = (data.get("recenttracks") or {}).get("track") or []
        if isinstance(tracks, dict):  # a single track comes back as an object, not a list
            tracks = [tracks]
        return [t for t in (normalize_scrobble(t) for t in tracks) if t]

    async def close(self) -> None:
        if self._client is not None:
            await self._client.aclose()
            self._client = None
