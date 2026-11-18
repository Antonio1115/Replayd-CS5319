"""The main request flows. Unlike the Event-Driven build there is nothing to
wait for: every effect of a request is visible as soon as it returns."""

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


# The admin account created from settings on startup (there is no built-in default admin).
ADMIN_USERNAME, ADMIN_PASSWORD = "replayd_admin", "admin-password-123"


@pytest.fixture
def client(tmp_path):
    app = create_app(
        db_path=tmp_path / "test.db", secret="test-secret", preload_charts=False, admin=(ADMIN_USERNAME, ADMIN_PASSWORD)
    )
    with TestClient(app) as test_client:
        test_client.app_db_path = tmp_path / "test.db"
        yield test_client


def register(client, username):
    response = client.post("/api/auth/register", json={"username": username, "password": "secret123"})
    assert response.status_code == 201, response.text
    # Tests authenticate with explicit headers, so drop the session cookie the server also set.
    client.cookies.clear()
    return {"Authorization": f"Bearer {response.json()['token']}"}


def test_health_reports_architecture(client):
    health = client.get("/api/health").json()
    assert health["status"] == "ok" and health["architecture"] == "client-server"
    assert health["database"].startswith(("SQLite", "PostgreSQL"))


def test_profile_exists_as_soon_as_account_is_created(client):
    response = client.post("/api/auth/register", json={"username": "dana", "password": "secret123"})
    assert response.json()["user"] == {"id": response.json()["user"]["id"], "username": "dana", "is_admin": False}
    profile = client.get("/api/profiles/dana").json()
    assert profile["display_name"] == "dana" and profile["review_count"] == 0


def test_review_updates_everything_before_responding(client):
    alice = register(client, "alice")
    bob = register(client, "bob")

    followed = client.post("/api/profiles/alice/follow", headers=bob)
    assert followed.status_code == 200
    assert followed.json()["followers_count"] == 1

    submitted = client.post("/api/reviews", json={**ALBUM, "rating": 4, "body": "Great"}, headers=alice)
    assert submitted.status_code == 201
    review = submitted.json()
    assert review["username"] == "alice" and review["title"] == "Blonde" and review["avatar_url"] is None

    # No waiting: catalog stats, profile counts and the follower's feed are already current.
    item = client.get(f"/api/catalog/items/{ALBUM['item_id']}").json()
    assert item["review_count"] == 1
    assert item["avg_rating"] == 4.0

    assert [r["id"] for r in client.get("/api/feed", headers=bob).json()] == [review["id"]]
    assert client.get("/api/feed", headers=alice).json() == []

    profile = client.get("/api/profiles/alice").json()
    assert profile["review_count"] == 1
    assert profile["last_active_at"] == review["created_at"]

    assert [r["id"] for r in client.get("/api/reviews/recent").json()] == [review["id"]]
    assert [r["id"] for r in client.get(f"/api/reviews/item/{ALBUM['item_id']}").json()] == [review["id"]]
    assert [r["id"] for r in client.get("/api/reviews/user/ALICE").json()] == [review["id"]]


def test_average_over_several_reviews(client):
    for name, rating in (("ann", 5), ("ben", 4), ("cat", 2)):
        client.post("/api/reviews", json={**ALBUM, "rating": rating}, headers=register(client, name))
    item = client.get(f"/api/catalog/items/{ALBUM['item_id']}").json()
    assert item["review_count"] == 3 and item["avg_rating"] == 3.67


def test_follow_shows_past_reviews_and_unfollow_clears_feed(client):
    alice = register(client, "alice")
    bob = register(client, "bob")
    client.post("/api/reviews", json={**ALBUM, "rating": 5}, headers=alice)

    client.post("/api/profiles/alice/follow", headers=bob)
    assert len(client.get("/api/feed", headers=bob).json()) == 1

    unfollowed = client.delete("/api/profiles/alice/follow", headers=bob)
    assert unfollowed.json()["followers_count"] == 0
    assert client.get("/api/feed", headers=bob).json() == []


def test_followers_and_following_lists(client):
    alice = register(client, "alice")
    bob = register(client, "bob")
    register(client, "carol")
    client.post("/api/profiles/carol/follow", headers=alice)
    client.post("/api/profiles/carol/follow", headers=bob)
    assert {p["username"] for p in client.get("/api/profiles/carol/followers").json()} == {"alice", "bob"}
    assert [p["username"] for p in client.get("/api/profiles/alice/following").json()] == ["carol"]
    assert client.get("/api/profiles", params={"q": ""}).json()[0]["username"] == "carol"  # most followers first
    assert client.get("/api/profiles/carol", headers=alice).json()["is_following"] is True


def test_edit_profile_and_top_four(client):
    alice = register(client, "alice")
    favorites = [{"item_id": f"album-{i}", "title": f"A{i}", "artist": "X", "artwork_url": None} for i in range(4)]
    updated = client.put(
        "/api/profiles/me", json={"display_name": "Alice", "bio": "hi", "favorite_albums": favorites}, headers=alice
    )
    assert updated.status_code == 200
    assert updated.json()["display_name"] == "Alice" and len(updated.json()["favorite_albums"]) == 4
    assert client.put("/api/profiles/me", json={"favorite_albums": favorites + favorites[:1]}, headers=alice).status_code == 422
    assert client.put("/api/profiles/me", json={"favorite_albums": favorites[:1] * 2}, headers=alice).status_code == 422


def test_auth_rules(client):
    register(client, "carol")
    assert client.post("/api/auth/register", json={"username": "CAROL", "password": "secret123"}).status_code == 409
    assert client.post("/api/auth/register", json={"username": "bad name", "password": "secret123"}).status_code == 422
    assert client.post("/api/auth/login", json={"username": "carol", "password": "wrongpass"}).status_code == 401
    assert client.post("/api/reviews", json={**ALBUM, "rating": 3}).status_code == 401
    assert client.get("/api/feed").status_code == 401

    carol = {"Authorization": f"Bearer {client.post('/api/auth/login', json={'username': 'carol', 'password': 'secret123'}).json()['token']}"}
    assert client.get("/api/auth/me", headers=carol).json()["username"] == "carol"
    assert client.post("/api/profiles/carol/follow", headers=carol).status_code == 400
    assert client.post("/api/reviews", json={**ALBUM, "rating": 6}, headers=carol).status_code == 422
    assert client.get("/api/profiles/nobody").status_code == 404


def test_no_event_monitor_in_this_build(client):
    assert client.get("/api/events").status_code == 404


def test_failed_side_effect_rolls_back_the_review(tmp_path, monkeypatch):
    """The trade-off of doing everything in one transaction: if any step fails,
    the whole request fails and nothing is saved (Event-Driven would keep the review)."""
    from app.services.catalog_service import CatalogService

    def broken(self, conn, item_id, rating):
        raise RuntimeError("catalog update failed")

    monkeypatch.setattr(CatalogService, "record_rating", broken)
    app = create_app(db_path=tmp_path / "t.db", secret="s", preload_charts=False)
    with TestClient(app, raise_server_exceptions=False) as client:
        alice = register(client, "alice")
        assert client.post("/api/reviews", json={**ALBUM, "rating": 4}, headers=alice).status_code == 500
        assert client.get("/api/reviews/recent").json() == []
        assert client.get("/api/profiles/alice").json()["last_active_at"] is None
