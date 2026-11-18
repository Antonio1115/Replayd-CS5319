import asyncio
import json
import logging
import sqlite3
import time
from pathlib import Path

import httpx
from fastapi import APIRouter, HTTPException, Query, Request, status

from app.db import utc_now
from app.security import RateLimiter, client_ip
from app.services.base import Service
from app.services.genres import GENRES, GENRES_BY_SLUG, Genre
from app.services.itunes_client import ITunesBusy, ITunesClient, normalize, normalize_track

log = logging.getLogger("replayd.catalog")

ITEM_COLUMNS = (
    "item_id, item_type, title, artist, album_title, artwork_url, release_date, genre, rating_sum, review_count"
)
SEARCH_ENTITIES = {"album": ["album"], "song": ["song"], "all": ["album", "song"]}
FEATURED_LISTS = ("classic_albums", "classic_songs", "trending_albums", "trending_songs")
CHART_SIZE = 20
GENRE_CHART_SIZE = 16
TRACKS_CACHE_SECONDS = 7 * 24 * 3600
METADATA_FIELDS = ("item_id", "item_type", "title", "artist", "album_title", "artwork_url", "release_date", "genre")
CHART_ATTEMPTS = 3  # Apple's chart feed occasionally returns 502/504
SEARCH_CACHE_SECONDS = 24 * 3600  # repeat searches are answered from the database for a day
SEARCH_CACHE_KEEP_SECONDS = 7 * 24 * 3600  # older entries are kept as a fallback for a week, then dropped
SEARCHES_PER_MINUTE = 30  # per visitor (IP address)


def busy(error: ITunesBusy) -> HTTPException:
    return HTTPException(
        status.HTTP_503_SERVICE_UNAVAILABLE, "Music search is busy right now. Try again in a moment.",
        headers={"Retry-After": str(error.retry_after)},
    )


class CatalogService(Service):
    name = "catalog"

    def __init__(self, *args, itunes: ITunesClient, seed_path: Path | None = None, preload_charts: bool = False, **kwargs):
        super().__init__(*args, **kwargs)
        self.itunes = itunes
        self.seed_path = seed_path
        self.preload_charts = preload_charts
        self.searches = RateLimiter(SEARCHES_PER_MINUTE, 60)

    def init_schema(self) -> None:
        self.db.executescript(
            """
            CREATE TABLE IF NOT EXISTS catalog_items (
                item_id      TEXT PRIMARY KEY,
                item_type    TEXT NOT NULL CHECK (item_type IN ('album', 'song')),
                title        TEXT NOT NULL,
                artist       TEXT NOT NULL,
                album_title  TEXT,
                artwork_url  TEXT,
                release_date TEXT,
                genre        TEXT,
                rating_sum   INTEGER NOT NULL DEFAULT 0,
                review_count INTEGER NOT NULL DEFAULT 0,
                updated_at   TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS catalog_tracks (
                item_id    TEXT PRIMARY KEY REFERENCES catalog_items(item_id),
                data       TEXT NOT NULL,
                fetched_at {real} NOT NULL
            );
            CREATE TABLE IF NOT EXISTS catalog_featured (
                list_name TEXT NOT NULL,
                position  INTEGER NOT NULL,
                item_id   TEXT NOT NULL REFERENCES catalog_items(item_id),
                PRIMARY KEY (list_name, item_id)
            );
            CREATE TABLE IF NOT EXISTS search_cache (
                cache_key  TEXT PRIMARY KEY,
                item_ids   TEXT NOT NULL,
                fetched_at {real} NOT NULL
            );
            """
        )
        self._load_seed()

    # ---- called directly by ReviewService, inside its transaction ----------------------

    def ensure_item(self, conn: sqlite3.Connection, item: dict) -> None:
        """Make sure a reviewed item exists, using the details the client sent."""
        conn.execute(
            "INSERT INTO catalog_items "
            "(item_id, item_type, title, artist, album_title, artwork_url, release_date, updated_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?) ON CONFLICT DO NOTHING",
            (item["item_id"], item["item_type"], item["title"], item["artist"], item.get("album_title"),
             item.get("artwork_url"), item.get("release_date"), utc_now()),
        )

    def recompute_rating(self, conn: sqlite3.Connection, item_id: str) -> None:
        """Rebuild an item's average from the reviews that count: not hidden by moderators, and not
        written by a suspended or deleted account. Used after moderation and account deletion."""
        row = conn.execute(
            "SELECT COALESCE(SUM(r.rating), 0) AS total, COUNT(*) AS n FROM reviews r JOIN users u ON u.id = r.user_id "
            "WHERE r.item_id = ? AND r.hidden_at IS NULL AND u.suspended_at IS NULL",
            (item_id,),
        ).fetchone()
        conn.execute(
            "UPDATE catalog_items SET rating_sum = ?, review_count = ?, updated_at = ? WHERE item_id = ?",
            (row["total"], row["n"], utc_now(), item_id),
        )

    def remove_rating(self, conn: sqlite3.Connection, item_id: str, rating: int) -> None:
        """Take one rating back out of an item's average (used when an account is deleted)."""
        conn.execute(
            "UPDATE catalog_items SET rating_sum = rating_sum - ?, review_count = review_count - 1, updated_at = ? "
            "WHERE item_id = ? AND review_count > 0",
            (rating, utc_now(), item_id),
        )

    def record_rating(self, conn: sqlite3.Connection, item_id: str, rating: int) -> None:
        """Add one rating to an item's average. Committed together with the review."""
        conn.execute(
            "UPDATE catalog_items SET rating_sum = rating_sum + ?, review_count = review_count + 1, updated_at = ? "
            "WHERE item_id = ?",
            (rating, utc_now(), item_id),
        )

    # ---- preloading -----------------------------------------------------------------

    def _replace_featured(self, list_name: str, items: list[dict]) -> None:
        with self.db.connect() as conn:
            self._upsert_metadata(conn, items)
            conn.execute("DELETE FROM catalog_featured WHERE list_name = ?", (list_name,))
            conn.executemany(
                "INSERT INTO catalog_featured (list_name, position, item_id) VALUES (?, ?, ?) ON CONFLICT DO NOTHING",
                [(list_name, i, item["item_id"]) for i, item in enumerate(items)],
            )

    def _load_seed(self) -> None:
        """Load the bundled list of well-known albums and songs. Works offline."""
        if not self.seed_path or not self.seed_path.exists():
            return
        items = json.loads(self.seed_path.read_text(encoding="utf-8"))
        self._replace_featured("classic_albums", [i for i in items if i["item_type"] == "album"])
        self._replace_featured("classic_songs", [i for i in items if i["item_type"] == "song"])
        log.info("Preloaded %d catalog items from %s", len(items), self.seed_path.name)

    async def _refresh_list(self, list_name: str, fetch) -> None:
        """Fetch a chart with retries and store it. A failure keeps the previous list."""
        for attempt in range(CHART_ATTEMPTS):
            try:
                items = await fetch()
            except (httpx.HTTPError, ValueError) as exc:
                log.warning(
                    "%s attempt %d/%d failed: %s %s", list_name, attempt + 1, CHART_ATTEMPTS, type(exc).__name__, exc
                )
                if attempt + 1 < CHART_ATTEMPTS:
                    await asyncio.sleep(2 ** attempt)
                continue
            if items:
                self._replace_featured(list_name, items)
                log.info("Preloaded %d items into %s", len(items), list_name)
            return

    async def on_startup(self) -> None:
        """Refresh trending and per-genre lists from Apple's charts, in the background."""
        if not self.preload_charts:
            return
        for kind in ("album", "song"):
            await self._refresh_list(f"trending_{kind}s", lambda kind=kind: self.itunes.top_chart(kind, CHART_SIZE))
        for genre in GENRES:
            for kind in ("album", "song"):
                await self._refresh_list(
                    self._genre_list(genre, kind),
                    lambda genre=genre, kind=kind: self.itunes.genre_chart(kind, genre.itunes_id, GENRE_CHART_SIZE),
                )

    @staticmethod
    def _genre_list(genre: Genre, kind: str) -> str:
        return f"genre_{genre.slug}_{kind}s"

    def _genre_items(self, genre: Genre, kind: str, limit: int) -> list[dict]:
        """A genre's chart, or, if the chart was never loaded, matching items already in the catalog."""
        items = self._featured(self._genre_list(genre, kind), limit)
        if items:
            return items
        placeholders = ",".join("?" * len(genre.matches))
        with self.db.read() as conn:
            rows = conn.execute(
                f"SELECT {ITEM_COLUMNS} FROM catalog_items WHERE item_type = ? AND genre IN ({placeholders}) "
                "ORDER BY review_count DESC, updated_at DESC LIMIT ?",
                (kind, *genre.matches, limit),
            ).fetchall()
        return [self._serialize(r) for r in rows]

    def _home_sections(self, kind: str, limit: int) -> list[dict]:
        """The Home page as an ordered list of shelves, decided here rather than in the frontend."""
        kinds = ["album", "song"] if kind == "all" else [kind]
        sections: list[dict] = []

        def add(section_id, title, subtitle, items, *, ranked=False, link=None):
            items = [i for i in items if i["item_type"] in kinds]
            if items:
                sections.append(
                    {"id": section_id, "title": title, "subtitle": subtitle, "items": items, "ranked": ranked, "link": link}
                )

        for k in kinds:
            add(f"trending_{k}s", f"Trending {k.title()}s", "Most played on Apple Music this week",
                self._featured(f"trending_{k}s", limit), ranked=True)
        add("top_rated", "Top Rated on Replayd", "Highest average rating from our community", self._top_rated(limit))
        # Genre shelves show albums on the "All" view and songs on the "Songs" view.
        genre_kind = "song" if kind == "song" else "album"
        for genre in GENRES:
            add(f"genre_{genre.slug}", genre.name, f"Top {genre_kind}s right now",
                self._genre_items(genre, genre_kind, limit), link=f"/genre/{genre.slug}")
        for k in kinds:
            add(f"classic_{k}s", f"Classic {k.title()}s", "All-time favorites to get you started",
                self._featured(f"classic_{k}s", limit))
        return sections

    def _featured(self, list_name: str, limit: int) -> list[dict]:
        with self.db.read() as conn:
            rows = conn.execute(
                f"SELECT {', '.join('c.' + c.strip() for c in ITEM_COLUMNS.split(','))} "
                "FROM catalog_featured f JOIN catalog_items c ON c.item_id = f.item_id "
                "WHERE f.list_name = ? ORDER BY f.position LIMIT ?",
                (list_name, limit),
            ).fetchall()
        return [self._serialize(r) for r in rows]

    def _top_rated(self, limit: int) -> list[dict]:
        with self.db.read() as conn:
            rows = conn.execute(
                f"SELECT {ITEM_COLUMNS} FROM catalog_items WHERE review_count > 0 "
                "ORDER BY CAST(rating_sum AS REAL) / review_count DESC, review_count DESC, title LIMIT ?",
                (limit,),
            ).fetchall()
        return [self._serialize(r) for r in rows]

    @staticmethod
    def _serialize(row) -> dict:
        data = dict(row)
        rating_sum = data.pop("rating_sum")
        data["avg_rating"] = round(rating_sum / data["review_count"], 2) if data["review_count"] else None
        return data

    @staticmethod
    def _upsert_metadata(conn: sqlite3.Connection, items: list[dict]) -> None:
        now = utc_now()
        conn.executemany(
            "INSERT INTO catalog_items (item_id, item_type, title, artist, album_title, artwork_url, release_date, genre, updated_at) "
            "VALUES (:item_id, :item_type, :title, :artist, :album_title, :artwork_url, :release_date, :genre, :updated_at) "
            "ON CONFLICT(item_id) DO UPDATE SET title = excluded.title, artist = excluded.artist, "
            "album_title = COALESCE(excluded.album_title, catalog_items.album_title), "
            "artwork_url = COALESCE(excluded.artwork_url, catalog_items.artwork_url), "
            "release_date = COALESCE(excluded.release_date, catalog_items.release_date), "
            "genre = COALESCE(excluded.genre, catalog_items.genre), updated_at = excluded.updated_at",
            [{**item, "updated_at": now} for item in items],
        )

    def _fetch(self, conn: sqlite3.Connection, item_ids: list[str]) -> dict[str, dict]:
        if not item_ids:
            return {}
        placeholders = ",".join("?" * len(item_ids))
        rows = conn.execute(
            f"SELECT {ITEM_COLUMNS} FROM catalog_items WHERE item_id IN ({placeholders})", item_ids
        ).fetchall()
        return {r["item_id"]: self._serialize(r) for r in rows}

    async def _tracks(self, item_id: str) -> dict:
        """An album's tracklist (or a song by itself) with 30-second preview URLs and Apple Music
        links, fetched from iTunes once and cached for a week."""
        with self.db.read() as conn:
            cached = conn.execute("SELECT data, fetched_at FROM catalog_tracks WHERE item_id = ?", (item_id,)).fetchone()
        if cached and time.time() - cached["fetched_at"] < TRACKS_CACHE_SECONDS:
            return json.loads(cached["data"])

        kind, _, itunes_id = item_id.partition("-")
        if kind not in ("album", "song") or not itunes_id.isdigit():
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Item not found")
        try:
            results = await self.itunes.lookup(itunes_id, entity="song" if kind == "album" else None)
        except ITunesBusy as error:
            if cached:  # an out-of-date tracklist beats none
                return json.loads(cached["data"])
            raise busy(error)
        except httpx.HTTPError:
            raise HTTPException(status.HTTP_502_BAD_GATEWAY, "Music catalog is temporarily unavailable")

        album = None
        tracks = []
        for result in results:
            if kind == "album" and result.get("wrapperType") == "collection":
                album = result
            track = normalize_track(result)
            if track:
                tracks.append(track)
        apple_url = album.get("collectionViewUrl") if album else (tracks[0]["apple_url"] if tracks else None)
        tracks.sort(key=lambda t: (t["disc_number"] or 1, t["track_number"] or 0))
        if not tracks and album is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Item not found")

        data = {"item_id": item_id, "apple_url": apple_url, "tracks": tracks}
        with self.db.connect() as conn:
            # The album itself and every song on it become catalog items, so each song can be opened
            # and reviewed. One transaction: the cache never points at items that weren't saved.
            parent = normalize(album) if album else None
            self._upsert_metadata(conn, [*([parent] if parent else []), *[{k: t[k] for k in METADATA_FIELDS} for t in tracks]])
            conn.execute(
                "INSERT INTO catalog_tracks (item_id, data, fetched_at) VALUES (?, ?, ?) "
                "ON CONFLICT(item_id) DO UPDATE SET data = excluded.data, fetched_at = excluded.fetched_at",
                (item_id, json.dumps(data), time.time()),
            )
        return data

    async def _lookup_remote(self, item_id: str) -> dict | None:
        kind, _, itunes_id = item_id.partition("-")
        if kind not in ("album", "song") or not itunes_id.isdigit():
            return None
        try:
            results = await self.itunes.lookup(itunes_id)
        except ITunesBusy as error:
            raise busy(error)
        except httpx.HTTPError:
            raise HTTPException(status.HTTP_502_BAD_GATEWAY, "Music catalog is temporarily unavailable")
        for result in results:
            item = normalize(result)
            if item and item["item_id"] == item_id:
                return item
        return None

    def _cached_search(self, cached) -> list[dict]:
        item_ids = json.loads(cached["item_ids"])
        with self.db.read() as conn:
            stored = self._fetch(conn, item_ids)
        return [stored[i] for i in item_ids if i in stored]

    def routes(self) -> APIRouter:
        api = APIRouter(prefix="/api/catalog", tags=["catalog"])

        @api.get("/search")
        async def search(
            request: Request,
            term: str = Query(min_length=1, max_length=100),
            kind: str = Query("all", alias="type", pattern="^(all|album|song)$"),
            limit: int = Query(20, ge=1, le=50),
        ):
            self.searches.take(f"ip:{client_ip(request)}", "You're searching too fast. Try again in a moment.")
            key = f"{kind}|{limit}|{' '.join(term.lower().split())}"
            with self.db.read() as conn:
                cached = conn.execute("SELECT item_ids, fetched_at FROM search_cache WHERE cache_key = ?", (key,)).fetchone()
            if cached and time.time() - cached["fetched_at"] < SEARCH_CACHE_SECONDS:
                return self._cached_search(cached)

            entities = SEARCH_ENTITIES[kind]
            per_entity = limit if len(entities) == 1 else max(1, limit // len(entities))
            try:
                batches = await asyncio.gather(
                    *(self.itunes.search(term.strip(), entity, per_entity) for entity in entities)
                )
            except ITunesBusy as error:
                if cached:  # older results beat an error
                    return self._cached_search(cached)
                raise busy(error)
            except httpx.HTTPError:
                if cached:
                    return self._cached_search(cached)
                raise HTTPException(status.HTTP_502_BAD_GATEWAY, "Music search is temporarily unavailable")

            items: dict[str, dict] = {}
            for batch in batches:
                for result in batch:
                    item = normalize(result)
                    if item and item["item_id"] not in items:
                        items[item["item_id"]] = item
            with self.db.connect() as conn:
                self._upsert_metadata(conn, list(items.values()))
                stored = self._fetch(conn, list(items))
                now = time.time()
                conn.execute("DELETE FROM search_cache WHERE fetched_at < ?", (now - SEARCH_CACHE_KEEP_SECONDS,))
                conn.execute(
                    "INSERT INTO search_cache (cache_key, item_ids, fetched_at) VALUES (?, ?, ?) "
                    "ON CONFLICT(cache_key) DO UPDATE SET item_ids = excluded.item_ids, fetched_at = excluded.fetched_at",
                    (key, json.dumps(list(items)), now),
                )
            return [stored[item_id] for item_id in items]

        @api.get("/featured")
        def featured(limit: int = Query(12, ge=1, le=CHART_SIZE)):
            """Preloaded lists for the home page, plus the best-rated items on Replayd."""
            lists = {name: self._featured(name, limit) for name in FEATURED_LISTS}
            lists["top_rated"] = self._top_rated(limit)
            return lists

        @api.get("/home")
        def home(
            kind: str = Query("all", alias="type", pattern="^(all|album|song)$"),
            limit: int = Query(12, ge=1, le=CHART_SIZE),
        ):
            return {"sections": self._home_sections(kind, limit)}

        @api.get("/genres")
        def genres():
            # Each genre carries the artwork of its current #1 album, for the Browse tiles.
            result = []
            for g in GENRES:
                top = self._genre_items(g, "album", 1)
                result.append({**g.public(), "cover_url": top[0]["artwork_url"] if top else None})
            return result

        @api.get("/genres/{slug}")
        def genre(slug: str, limit: int = Query(GENRE_CHART_SIZE, ge=1, le=50)):
            genre = GENRES_BY_SLUG.get(slug)
            if genre is None:
                raise HTTPException(status.HTTP_404_NOT_FOUND, "Genre not found")
            return {
                "genre": genre.public(),
                "albums": self._genre_items(genre, "album", limit),
                "songs": self._genre_items(genre, "song", limit),
            }

        @api.get("/items/{item_id}/tracks")
        async def tracks(item_id: str):
            """Playable tracks for an album (its tracklist) or a song (just itself). The audio
            itself streams straight from Apple to the browser."""
            return await self._tracks(item_id)

        @api.get("/items/{item_id}")
        async def get_item(item_id: str):
            with self.db.read() as conn:
                stored = self._fetch(conn, [item_id])
            if item_id in stored:
                return stored[item_id]
            item = await self._lookup_remote(item_id)
            if item is None:
                raise HTTPException(status.HTTP_404_NOT_FOUND, "Item not found")
            with self.db.connect() as conn:
                self._upsert_metadata(conn, [item])
                return self._fetch(conn, [item_id])[item_id]

        return api
