import asyncio

import httpx
from fastapi import APIRouter, HTTPException, Query, status

from app.events import Event, EventType, utc_now
from app.services.base import Service
from app.services.itunes_client import ITunesClient, normalize

ITEM_COLUMNS = (
    "item_id, item_type, title, artist, album_title, artwork_url, release_date, genre, rating_sum, review_count"
)
SEARCH_ENTITIES = {"album": ["album"], "song": ["song"], "all": ["album", "song"]}


class CatalogService(Service):
    name = "catalog"

    def __init__(self, *args, itunes: ITunesClient, **kwargs):
        super().__init__(*args, **kwargs)
        self.itunes = itunes

    def init_schema(self) -> None:
        self.db.executescript(
            """
            CREATE TABLE IF NOT EXISTS catalog_items (
                item_id      TEXT PRIMARY KEY,
                item_type    TEXT NOT NULL,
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
            """
        )

    def register_subscriptions(self) -> None:
        self.subscribe(EventType.REVIEW_SUBMITTED, self._on_review_submitted)

    async def _on_review_submitted(self, event: Event) -> None:
        p = event.payload
        with self.db.connect() as conn:
            conn.execute(
                "INSERT OR IGNORE INTO catalog_items (item_id, item_type, title, artist, artwork_url, release_date, updated_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?)",
                (p["item_id"], p["item_type"], p["title"], p["artist"], p.get("artwork_url"), p.get("release_date"), utc_now()),
            )
            conn.execute(
                "UPDATE catalog_items SET rating_sum = rating_sum + ?, review_count = review_count + 1, updated_at = ? "
                "WHERE item_id = ?",
                (p["rating"], utc_now(), p["item_id"]),
            )

    @staticmethod
    def _serialize(row) -> dict:
        data = dict(row)
        rating_sum = data.pop("rating_sum")
        data["avg_rating"] = round(rating_sum / data["review_count"], 2) if data["review_count"] else None
        return data

    def _upsert_metadata(self, items: list[dict]) -> None:
        now = utc_now()
        with self.db.connect() as conn:
            conn.executemany(
                "INSERT INTO catalog_items (item_id, item_type, title, artist, album_title, artwork_url, release_date, genre, updated_at) "
                "VALUES (:item_id, :item_type, :title, :artist, :album_title, :artwork_url, :release_date, :genre, :updated_at) "
                "ON CONFLICT(item_id) DO UPDATE SET title = excluded.title, artist = excluded.artist, "
                "album_title = excluded.album_title, artwork_url = excluded.artwork_url, "
                "release_date = excluded.release_date, genre = excluded.genre, updated_at = excluded.updated_at",
                [{**item, "updated_at": now} for item in items],
            )

    def _fetch(self, item_ids: list[str]) -> dict[str, dict]:
        if not item_ids:
            return {}
        placeholders = ",".join("?" * len(item_ids))
        with self.db.connect() as conn:
            rows = conn.execute(
                f"SELECT {ITEM_COLUMNS} FROM catalog_items WHERE item_id IN ({placeholders})", item_ids
            ).fetchall()
        return {r["item_id"]: self._serialize(r) for r in rows}

    async def _lookup_remote(self, item_id: str) -> dict | None:
        kind, _, itunes_id = item_id.partition("-")
        if kind not in ("album", "song") or not itunes_id.isdigit():
            return None
        try:
            results = await self.itunes.lookup(itunes_id)
        except httpx.HTTPError:
            raise HTTPException(status.HTTP_502_BAD_GATEWAY, "Music catalog is temporarily unavailable")
        for result in results:
            item = normalize(result)
            if item and item["item_id"] == item_id:
                return item
        return None

    def routes(self) -> APIRouter:
        api = APIRouter(prefix="/api/catalog", tags=["catalog"])

        @api.get("/search")
        async def search(
            term: str = Query(min_length=1, max_length=100),
            kind: str = Query("all", alias="type", pattern="^(all|album|song)$"),
            limit: int = Query(20, ge=1, le=50),
        ):
            entities = SEARCH_ENTITIES[kind]
            per_entity = limit if len(entities) == 1 else max(1, limit // len(entities))
            try:
                batches = await asyncio.gather(
                    *(self.itunes.search(term.strip(), entity, per_entity) for entity in entities)
                )
            except httpx.HTTPError:
                raise HTTPException(status.HTTP_502_BAD_GATEWAY, "Music search is temporarily unavailable")

            items: dict[str, dict] = {}
            for batch in batches:
                for result in batch:
                    item = normalize(result)
                    if item and item["item_id"] not in items:
                        items[item["item_id"]] = item
            if not items:
                return []
            self._upsert_metadata(list(items.values()))
            stored = self._fetch(list(items))
            return [stored[item_id] for item_id in items]

        @api.get("/items/{item_id}")
        async def get_item(item_id: str):
            stored = self._fetch([item_id])
            if item_id in stored:
                return stored[item_id]
            item = await self._lookup_remote(item_id)
            if item is None:
                raise HTTPException(status.HTTP_404_NOT_FOUND, "Item not found")
            self._upsert_metadata([item])
            return self._fetch([item_id])[item_id]

        return api
