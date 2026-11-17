from typing import Any

import httpx

from app.config import CHARTS_BASE_URL, ITUNES_BASE_URL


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


class ITunesClient:
    def __init__(
        self, base_url: str = ITUNES_BASE_URL, charts_url: str = CHARTS_BASE_URL, timeout: float = 8.0
    ):
        self._base_url = base_url
        self._charts_url = charts_url
        self._timeout = timeout
        self._client: httpx.AsyncClient | None = None

    def _http(self) -> httpx.AsyncClient:
        if self._client is None:
            self._client = httpx.AsyncClient(base_url=self._base_url, timeout=self._timeout)
        return self._client

    async def search(self, term: str, entity: str, limit: int) -> list[dict[str, Any]]:
        response = await self._http().get(
            "/search", params={"term": term, "media": "music", "entity": entity, "limit": limit}
        )
        response.raise_for_status()
        return response.json().get("results", [])

    async def lookup(self, itunes_id: str) -> list[dict[str, Any]]:
        response = await self._http().get("/lookup", params={"id": itunes_id})
        response.raise_for_status()
        return response.json().get("results", [])

    async def top_chart(self, kind: str, limit: int = 20) -> list[dict[str, Any]]:
        """Current most-played albums or songs in the US store, already normalized."""
        response = await self._http().get(f"{self._charts_url}/{limit}/{kind}s.json")
        response.raise_for_status()
        results = response.json().get("feed", {}).get("results", [])
        return [item for item in (normalize_chart(r, kind) for r in results) if item]

    async def close(self) -> None:
        if self._client is not None:
            await self._client.aclose()
            self._client = None
