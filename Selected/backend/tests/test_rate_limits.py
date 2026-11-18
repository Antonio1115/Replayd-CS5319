"""Per-user limits on writes, and the shared iTunes budget with its search cache."""

import asyncio

import httpx
import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from app.services.itunes_client import ITunesBusy, ITunesClient
from tests.test_request_flow import ALBUM, client, register  # noqa: F401

RESULT = {
    "wrapperType": "collection", "collectionId": 1440857781, "collectionName": "Blonde",
    "artistName": "Frank Ocean", "artworkUrl100": None,
}


def test_reviews_are_limited_per_user(client):
    alice, bob = register(client, "alice"), register(client, "bob")
    codes = [client.post("/api/reviews", json={**ALBUM, "rating": 3}, headers=alice).status_code for _ in range(21)]
    assert codes[:20] == [201] * 20 and codes[20] == 429
    # Someone else still has their own allowance.
    assert client.post("/api/reviews", json={**ALBUM, "rating": 3}, headers=bob).status_code == 201


def test_reports_are_limited(client):
    alice = register(client, "alice")
    review_ids = [
        client.post("/api/reviews", json={**ALBUM, "rating": 3}, headers=author).json()["id"]
        for author in (register(client, "bob"), register(client, "cara"))
        for _ in range(11)
    ]
    codes = [
        client.post("/api/reports", json={"target_type": "review", "review_id": r, "reason": "spam"}, headers=alice).status_code
        for r in review_ids[:21]
    ]
    assert codes.count(201) == 20 and codes[-1] == 429


def fake_apple(status=200):
    calls = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request.url.path)
        return httpx.Response(status, json={"results": [RESULT]})

    return calls, httpx.MockTransport(handler)


def test_itunes_budget_and_cool_down():
    calls, transport = fake_apple()
    itunes = ITunesClient(base_url="https://apple.test", budget_per_minute=2, transport=transport)

    async def run():
        await itunes.search("a", "album", 1)
        await itunes.search("b", "album", 1)
        with pytest.raises(ITunesBusy):
            await itunes.search("c", "album", 1)
        await itunes.close()

    asyncio.run(run())
    assert len(calls) == 2

    calls, transport = fake_apple(status=429)
    itunes = ITunesClient(base_url="https://apple.test", transport=transport)

    async def throttled():
        for _ in range(2):
            with pytest.raises(ITunesBusy):
                await itunes.search("a", "album", 1)
        await itunes.close()

    asyncio.run(throttled())
    assert len(calls) == 1  # after Apple said slow down, we stopped asking


def test_searches_are_cached_and_served_when_busy(tmp_path):
    calls, transport = fake_apple()
    itunes = ITunesClient(base_url="https://apple.test", budget_per_minute=1, transport=transport)
    app = create_app(db_path=tmp_path / "t.db", secret="s", preload_charts=False, itunes=itunes)
    with TestClient(app) as client:
        first = client.get("/api/catalog/search", params={"term": "Blonde", "type": "album"})
        assert [i["title"] for i in first.json()] == ["Blonde"]
        # Same search (any case or spacing) comes from the cache without calling Apple.
        again = client.get("/api/catalog/search", params={"term": "  blonde ", "type": "album"})
        assert again.json() == first.json() and len(calls) == 1
        # A new search with the budget spent gets a 503 and a Retry-After.
        busy = client.get("/api/catalog/search", params={"term": "Channel Orange", "type": "album"})
        assert busy.status_code == 503 and int(busy.headers["Retry-After"]) > 0
