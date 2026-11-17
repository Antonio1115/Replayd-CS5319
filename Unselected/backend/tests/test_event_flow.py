import time

import pytest
from fastapi.testclient import TestClient

from app.main import create_app

ALBUM = {
    "item_id": "album-1440857781",
    "item_type": "album",
    "title": "Blonde",
    "artist": "Frank Ocean",
    "artwork_url": None,
    "release_date": "2016-08-20T07:00:00Z",
}


def wait_for(predicate, timeout=5.0):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        result = predicate()
        if result:
            return result
        time.sleep(0.02)
    raise AssertionError("condition not met before timeout")


@pytest.fixture
def client(tmp_path):
    app = create_app(
        db_path=tmp_path / "test.db", secret="test-secret", event_delay_ms=0, preload_charts=False
    )
    with TestClient(app) as test_client:
        test_client.app_db_path = tmp_path / "test.db"
        yield test_client


def register(client, username):
    response = client.post("/api/auth/register", json={"username": username, "password": "secret123"})
    assert response.status_code == 201, response.text
    wait_for(lambda: client.get(f"/api/profiles/{username}").status_code == 200)
    return {"Authorization": f"Bearer {response.json()['token']}"}


def admin(client):
    token = client.post("/api/auth/login", json={"username": "replayd_admin", "password": "replayd_admin"}).json()["token"]
    return {"Authorization": f"Bearer {token}"}


def all_events_settled(client):
    headers = admin(client)
    events = client.get("/api/events", params={"limit": 200}, headers=headers).json()
    subscriptions = client.get("/api/events/subscriptions", headers=headers).json()
    return all(
        {d["subscriber"] for d in e["deliveries"] if d["status"] == "delivered"} >= set(subscriptions.get(e["type"], []))
        for e in events
    )


def test_review_submission_fans_out_through_events(client):
    alice = register(client, "alice")
    bob = register(client, "bob")

    followed = client.post("/api/profiles/alice/follow", headers=bob)
    assert followed.status_code == 200
    assert followed.json()["followers_count"] == 1

    submitted = client.post("/api/reviews", json={**ALBUM, "rating": 4, "body": "Great"}, headers=alice)
    assert submitted.status_code == 201
    review_id = submitted.json()["id"]

    wait_for(lambda: all_events_settled(client))

    item = client.get(f"/api/catalog/items/{ALBUM['item_id']}").json()
    assert item["review_count"] == 1
    assert item["avg_rating"] == 4.0

    assert [r["id"] for r in client.get("/api/feed", headers=bob).json()] == [review_id]
    assert client.get("/api/feed", headers=alice).json() == []

    profile = client.get("/api/profiles/alice").json()
    assert profile["review_count"] == 1
    assert profile["last_active_at"] is not None

    event_types = {e["type"] for e in client.get("/api/events", headers=admin(client)).json()}
    assert {"UserRegistered", "UserFollowed", "ReviewSubmitted", "ActivityCreated"} <= event_types


def test_follow_backfills_and_unfollow_clears_feed(client):
    alice = register(client, "alice")
    bob = register(client, "bob")

    client.post("/api/reviews", json={**ALBUM, "rating": 5}, headers=alice)
    wait_for(lambda: all_events_settled(client))

    client.post("/api/profiles/alice/follow", headers=bob)
    wait_for(lambda: len(client.get("/api/feed", headers=bob).json()) == 1)

    unfollowed = client.delete("/api/profiles/alice/follow", headers=bob)
    assert unfollowed.json()["followers_count"] == 0
    wait_for(lambda: client.get("/api/feed", headers=bob).json() == [])


def test_auth_rules(client):
    register(client, "carol")
    assert client.post("/api/auth/register", json={"username": "carol", "password": "secret123"}).status_code == 409
    assert client.post("/api/auth/login", json={"username": "carol", "password": "wrongpass"}).status_code == 401
    assert client.post("/api/reviews", json={**ALBUM, "rating": 3}).status_code == 401

    carol = {"Authorization": f"Bearer {client.post('/api/auth/login', json={'username': 'carol', 'password': 'secret123'}).json()['token']}"}
    assert client.post("/api/profiles/carol/follow", headers=carol).status_code == 400
    assert client.post("/api/reviews", json={**ALBUM, "rating": 6}, headers=carol).status_code == 422
