"""Download my data, and delete my account."""

import json

from tests.test_friends import SONG, make_friends
from tests.test_request_flow import ALBUM, client, register  # noqa: F401

PNG = "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR4nGNgYGBgAAAABQABh6FO1AAAAABJRU5ErkJggg=="
TABLES_BY_USER = {
    "users": "id", "profiles": "user_id", "profile_avatars": "user_id", "reviews": "user_id",
    "activity": "user_id", "lastfm_links": "user_id", "sessions": "user_id",
}


def busy_alice(client):
    alice, bob = register(client, "alice"), register(client, "bob")
    make_friends(client, "alice", alice, "bob", bob)
    client.post("/api/profiles/bob/follow", headers=alice)
    client.post("/api/profiles/alice/follow", headers=bob)
    client.post("/api/reviews", json={**ALBUM, "rating": 5, "body": "mine"}, headers=alice)
    client.post("/api/reviews", json={**ALBUM, "rating": 1}, headers=bob)
    client.post("/api/activity/listens", json=SONG, headers=alice)
    client.put("/api/profiles/me/avatar", json={"image": PNG}, headers=alice)
    return alice, bob


def test_export_contains_my_data_but_no_secrets(client):
    alice, _ = busy_alice(client)
    response = client.get("/api/account/export", headers=alice)
    assert response.status_code == 200
    assert "attachment" in response.headers["content-disposition"] and "replayd-alice-" in response.headers["content-disposition"]
    data = response.json()
    assert data["account"]["username"] == "alice"
    assert data["profile"]["share_listening"] is True
    assert data["profile_picture"].startswith("data:image/png;base64,")
    assert [(r["title"], r["rating"], r["body"]) for r in data["reviews"]] == [("Blonde", 5, "mine")]
    assert data["following"] == ["bob"] and data["followers"] == ["bob"]
    assert data["friends"][0]["username"] == "bob" and data["friends"][0]["status"] == "accepted"
    assert [a["kind"] for a in data["activity"]] == ["listen"]
    text = json.dumps(data)
    assert "password" not in text.replace("Passwords", "") and "pbkdf2" not in text and "id_hash" not in text
    assert client.get("/api/account/export").status_code == 401


def test_delete_account_removes_everything(client):
    alice, bob = busy_alice(client)
    db = client.app.state.db
    with db.read() as conn:
        alice_id = conn.execute("SELECT id FROM users WHERE username = 'alice'").fetchone()["id"]

    assert client.request("DELETE", "/api/account", json={"password": "wrong-password"}, headers=alice).status_code == 403
    assert client.request("DELETE", "/api/account", json={"password": "secret123"}, headers=alice).status_code == 204

    with db.read() as conn:
        for table, column in TABLES_BY_USER.items():
            assert conn.execute(f"SELECT COUNT(*) AS n FROM {table} WHERE {column} = ?", (alice_id,)).fetchone()["n"] == 0, table
        assert conn.execute(
            "SELECT COUNT(*) AS n FROM follows WHERE ? IN (follower_id, followee_id)", (alice_id,)
        ).fetchone()["n"] == 0
        assert conn.execute(
            "SELECT COUNT(*) AS n FROM friendships WHERE ? IN (user_low, user_high)", (alice_id,)
        ).fetchone()["n"] == 0

    # Her session is gone, her rating no longer counts, and others' views are consistent.
    assert client.get("/api/auth/me", headers=alice).status_code == 401
    item = client.get(f"/api/catalog/items/{ALBUM['item_id']}").json()
    assert item["review_count"] == 1 and item["avg_rating"] == 1.0
    bob_profile = client.get("/api/profiles/bob", headers=bob).json()
    assert bob_profile["friends_count"] == 0 and bob_profile["followers_count"] == 0
    assert client.get("/api/profiles/alice").status_code == 404
    # The username is free again.
    register(client, "alice")
