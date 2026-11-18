import re
import time
from typing import Any

import httpx

from app.config import CHARTS_BASE_URL, ITUNES_BASE_URL
from app.security import RateLimiter

# Apple allows roughly 20 Search API calls a minute per server. Stay under that, shared by every
# visitor, and if Apple still answers 403/429 stop asking for a minute.
SEARCH_BUDGET_PER_MINUTE = 18
COOL_DOWN_SECONDS = 60


class ITunesBusy(Exception):
    """Out of request budget, or Apple asked us to back off. `retry_after` is in seconds."""

    def __init__(self, retry_after: int):
        super().__init__(f"iTunes is busy; retry in {retry_after}s")
        self.retry_after = retry_after


def _artwork(url: str | None) -> str | None:
    return url.replace("100x100bb", "600x600bb") if url else None


def normalize(result: dict[str, Any]) -> dict[str, Any] | None:
    """Map an iTunes Search API result onto Replayd's catalog item shape."""
    wrapper = result.get("wrapperType")
    if wrapper == "collection" and result.get("collectionId"):
        return {
            "item_id": f"album-{result['collectionId']}",
            "item_type": "album",
            "title": result.get("collectionName", ""),
            "artist": result.get("artistName", ""),
            "album_title": None,
            "artwork_url": _artwork(result.get("artworkUrl100")),
            "release_date": result.get("releaseDate"),
            "genre": result.get("primaryGenreName"),
        }
    if wrapper == "track" and result.get("kind") == "song" and result.get("trackId"):
        return {
            "item_id": f"song-{result['trackId']}",
            "item_type": "song",
            "title": result.get("trackName", ""),
            "artist": result.get("artistName", ""),
            "album_title": result.get("collectionName"),
            "artwork_url": _artwork(result.get("artworkUrl100")),
            "release_date": result.get("releaseDate"),
            "genre": result.get("primaryGenreName"),
        }
    return None


def normalize_track(result: dict[str, Any]) -> dict[str, Any] | None:
    """A playable track: catalog fields plus the 30-second preview and Apple Music link."""
    item = normalize(result)
    if item is None or item["item_type"] != "song":
        return None
    return {
        **item,
        "track_number": result.get("trackNumber"),
        "disc_number": result.get("discNumber"),
        "duration_ms": result.get("trackTimeMillis"),
        "preview_url": result.get("previewUrl"),
        "apple_url": result.get("trackViewUrl"),
    }


def normalize_chart(result: dict[str, Any], kind: str) -> dict[str, Any] | None:
    """Map an Apple Music top-chart entry onto Replayd's catalog item shape."""
    if not result.get("id") or kind not in ("album", "song"):
        return None
    genres = [g.get("name") for g in result.get("genres", []) if g.get("name") and g.get("name") != "Music"]
    return {
        "item_id": f"{kind}-{result['id']}",
        "item_type": kind,
        "title": result.get("name", ""),
        "artist": result.get("artistName", ""),
        "album_title": None,
        "artwork_url": _artwork(result.get("artworkUrl100")),
        "release_date": result.get("releaseDate"),
        "genre": genres[0] if genres else None,
    }


def normalize_genre_chart(entry: dict[str, Any], kind: str) -> dict[str, Any] | None:
    """Map an entry of the per-genre iTunes chart feed (an older feed format) onto a catalog item."""
    label = lambda key: (entry.get(key) or {}).get("label")  # noqa: E731
    item_id = ((entry.get("id") or {}).get("attributes") or {}).get("im:id")
    if not item_id or kind not in ("album", "song"):
        return None
    images = entry.get("im:image") or []
    artwork = re.sub(r"/\d+x\d+bb\.(png|jpg)$", "/600x600bb.jpg", images[-1]["label"]) if images else None
    collection = entry.get("im:collection") or {}
    return {
        "item_id": f"{kind}-{item_id}",
        "item_type": kind,
        "title": label("im:name") or "",
        "artist": label("im:artist") or "",
        "album_title": (collection.get("im:name") or {}).get("label") if kind == "song" else None,
        "artwork_url": artwork,
        "release_date": label("im:releaseDate"),
        "genre": ((entry.get("category") or {}).get("attributes") or {}).get("label"),
    }


class ITunesClient:
    def __init__(
        self, base_url: str = ITUNES_BASE_URL, charts_url: str = CHARTS_BASE_URL, timeout: float = 8.0,
        budget_per_minute: int = SEARCH_BUDGET_PER_MINUTE, transport: httpx.AsyncBaseTransport | None = None,
    ):
        self._base_url = base_url
        self._charts_url = charts_url
        self._timeout = timeout
        self._transport = transport
        self._client: httpx.AsyncClient | None = None
        self._budget = RateLimiter(budget_per_minute, 60)
        self._cool_down_until = 0.0

    def _http(self) -> httpx.AsyncClient:
        if self._client is None:
            self._client = httpx.AsyncClient(base_url=self._base_url, timeout=self._timeout, transport=self._transport)
        return self._client

    async def _rate_limited_get(self, path: str, params: dict) -> list[dict[str, Any]]:
        """GET from the Search API within the shared budget. Raises ITunesBusy instead of calling
        Apple when the budget is spent or Apple recently told us to slow down."""
        if (wait := self._cool_down_until - time.monotonic()) > 0:
            raise ITunesBusy(int(wait) + 1)
        if wait := self._budget.retry_after("itunes"):
            raise ITunesBusy(wait)
        self._budget.hit("itunes")
        response = await self._http().get(path, params=params)
        if response.status_code in (403, 429):
            self._cool_down_until = time.monotonic() + COOL_DOWN_SECONDS
            raise ITunesBusy(COOL_DOWN_SECONDS)
        response.raise_for_status()
        return response.json().get("results", [])

    async def search(self, term: str, entity: str, limit: int) -> list[dict[str, Any]]:
        return await self._rate_limited_get(
            "/search", {"term": term, "media": "music", "entity": entity, "limit": limit}
        )

    async def lookup(self, itunes_id: str, entity: str | None = None) -> list[dict[str, Any]]:
        params = {"id": itunes_id}
        if entity:
            params.update(entity=entity, limit=200)
        return await self._rate_limited_get("/lookup", params)

    async def top_chart(self, kind: str, limit: int = 20) -> list[dict[str, Any]]:
        """Current most-played albums or songs in the US store, already normalized."""
        response = await self._http().get(f"{self._charts_url}/{limit}/{kind}s.json")
        response.raise_for_status()
        results = response.json().get("feed", {}).get("results", [])
        return [item for item in (normalize_chart(r, kind) for r in results) if item]

    async def genre_chart(self, kind: str, genre_id: int, limit: int = 12) -> list[dict[str, Any]]:
        """Current top albums or songs in one genre (US iTunes Store), already normalized."""
        feed = "topalbums" if kind == "album" else "topsongs"
        response = await self._http().get(f"/us/rss/{feed}/limit={limit}/genre={genre_id}/json")
        response.raise_for_status()
        entries = response.json().get("feed", {}).get("entry", [])
        if isinstance(entries, dict):  # the feed returns a bare object when there is one entry
            entries = [entries]
        return [item for item in (normalize_genre_chart(e, kind) for e in entries) if item]

    async def close(self) -> None:
        if self._client is not None:
            await self._client.aclose()
            self._client = None
