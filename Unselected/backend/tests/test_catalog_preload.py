import json

import httpx
from fastapi.testclient import TestClient

from app import config
from app.services import catalog_service
from app.main import create_app
from app.services.itunes_client import ITunesClient, normalize_chart
from tests.test_event_flow import register, wait_for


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


def seed_items():
    return json.loads(config.SEED_CATALOG.read_text(encoding="utf-8"))


def test_seed_catalog_is_preloaded_without_network(tmp_path, monkeypatch):
    monkeypatch.setattr(catalog_service, "CHART_ATTEMPTS", 1)
    app = create_app(db_path=tmp_path / "t.db", secret="s", event_delay_ms=0, itunes=FakeCharts(fail=True), preload_charts=True)
    with TestClient(app) as client:
        featured = client.get("/api/catalog/featured", params={"limit": 20}).json()
        seed = seed_items()
        assert [i["item_id"] for i in featured["classic_albums"]] == [i["item_id"] for i in seed if i["item_type"] == "album"][:20]
        assert featured["classic_songs"] and all(i["item_type"] == "song" for i in featured["classic_songs"])
        assert featured["trending_albums"] == []  # chart fetch failed; the app still starts
        assert client.get(f"/api/catalog/items/{seed[0]['item_id']}").status_code == 200


def test_trending_charts_and_top_rated(tmp_path):
    app = create_app(db_path=tmp_path / "t.db", secret="s", event_delay_ms=0, itunes=FakeCharts(), preload_charts=True)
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
        top = wait_for(lambda: client.get("/api/catalog/featured").json()["top_rated"])
        assert top[0]["item_id"] == album["item_id"] and top[0]["avg_rating"] == 5.0
