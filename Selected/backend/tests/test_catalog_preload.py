import json
import time

import httpx
from fastapi.testclient import TestClient

from app import config
from app.main import create_app
from app.services import catalog_service
from app.services.itunes_client import ITunesClient, normalize_chart, normalize_genre_chart
from tests.test_request_flow import register


def wait_for(predicate, timeout=5.0):
    """Charts load in a background task after startup, so these tests poll for them."""
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        result = predicate()
        if result:
            return result
        time.sleep(0.02)
    raise AssertionError("condition not met before timeout")


class FakeCharts(ITunesClient):
    """ITunesClient that serves canned charts instead of calling Apple."""

    def __init__(self, fail=False):
        super().__init__()
        self.fail = fail

    async def top_chart(self, kind, limit=20):
        if self.fail:
            raise httpx.ConnectError("offline")
        return [
            normalize_chart(
                {"id": "900", "name": f"Hot {kind}", "artistName": "Someone", "genres": [{"name": "Pop"}]}, kind
            )
        ]

    async def genre_chart(self, kind, genre_id, limit=12):
        if self.fail:
            raise httpx.ConnectError("offline")
        return [
            normalize_genre_chart(
                {
                    "id": {"attributes": {"im:id": f"7{genre_id}"}},
                    "im:name": {"label": f"Genre {genre_id} {kind}"},
                    "im:artist": {"label": "Band"},
                    "im:image": [{"label": "https://img.example/a/170x170bb.png"}],
                    "category": {"attributes": {"label": "Rock"}},
                },
                kind,
            )
        ]


def seed_items():
    return json.loads(config.SEED_CATALOG.read_text(encoding="utf-8"))


def test_seed_catalog_is_preloaded_without_network(tmp_path, monkeypatch):
    monkeypatch.setattr(catalog_service, "CHART_ATTEMPTS", 1)
    app = create_app(db_path=tmp_path / "t.db", secret="s", itunes=FakeCharts(fail=True), preload_charts=True)
    with TestClient(app) as client:
        featured = client.get("/api/catalog/featured", params={"limit": 20}).json()
        seed = seed_items()
        assert [i["item_id"] for i in featured["classic_albums"]] == [i["item_id"] for i in seed if i["item_type"] == "album"][:20]
        assert featured["classic_songs"] and all(i["item_type"] == "song" for i in featured["classic_songs"])
        assert featured["trending_albums"] == []  # chart fetch failed; the app still starts
        assert client.get(f"/api/catalog/items/{seed[0]['item_id']}").status_code == 200


def test_trending_charts_and_top_rated(tmp_path):
    app = create_app(db_path=tmp_path / "t.db", secret="s", itunes=FakeCharts(), preload_charts=True)
    with TestClient(app) as client:
        featured = wait_for(lambda: (f := client.get("/api/catalog/featured").json())["trending_songs"] and f)
        assert featured["trending_albums"][0] == {
            "item_id": "album-900", "item_type": "album", "title": "Hot album", "artist": "Someone",
            "album_title": None, "artwork_url": None, "release_date": None, "genre": "Pop",
            "review_count": 0, "avg_rating": None,
        }

        album = featured["classic_albums"][0]
        alice = register(client, "alice")
        client.post("/api/reviews", json={**album, "rating": 5}, headers=alice)
        # Top rated is current immediately; no event to wait for.
        top = client.get("/api/catalog/featured").json()["top_rated"]
        assert top[0]["item_id"] == album["item_id"] and top[0]["avg_rating"] == 5.0


def test_home_sections_and_genres(tmp_path):
    app = create_app(db_path=tmp_path / "t.db", secret="s", itunes=FakeCharts(), preload_charts=True)
    with TestClient(app) as client:
        wait_for(lambda: any(s["id"] == "genre_kpop" for s in client.get("/api/catalog/home").json()["sections"]))
        sections = client.get("/api/catalog/home").json()["sections"]
        ids = [s["id"] for s in sections]
        assert ids[:2] == ["trending_albums", "trending_songs"]
        assert ids[-2:] == ["classic_albums", "classic_songs"]
        rock = next(s for s in sections if s["id"] == "genre_rock")
        assert rock["link"] == "/genre/rock"
        assert rock["items"][0]["item_id"] == "album-721"
        assert rock["items"][0]["artwork_url"] == "https://img.example/a/600x600bb.jpg"

        songs_only = client.get("/api/catalog/home", params={"type": "song"}).json()["sections"]
        assert all(i["item_type"] == "song" for s in songs_only for i in s["items"])
        assert "trending_albums" not in [s["id"] for s in songs_only]

        genres = client.get("/api/catalog/genres").json()
        rock_tile = next(g for g in genres if g["slug"] == "rock")
        assert rock_tile == {"slug": "rock", "name": "Rock", "itunes_id": 21, "hue": 15,
                             "cover_url": "https://img.example/a/600x600bb.jpg"}
        page = client.get("/api/catalog/genres/rock").json()
        assert page["albums"][0]["title"] == "Genre 21 album"
        assert page["songs"][0]["item_type"] == "song"
        assert client.get("/api/catalog/genres/polka").status_code == 404


def test_genre_shelf_falls_back_to_local_catalog(tmp_path, monkeypatch):
    monkeypatch.setattr(catalog_service, "CHART_ATTEMPTS", 1)
    app = create_app(db_path=tmp_path / "t.db", secret="s", itunes=FakeCharts(fail=True), preload_charts=True)
    with TestClient(app) as client:
        rock = client.get("/api/catalog/genres/rock").json()["albums"]
        assert rock and all(a["genre"] in ("Rock", "Hard Rock", "Classic Rock") for a in rock)
