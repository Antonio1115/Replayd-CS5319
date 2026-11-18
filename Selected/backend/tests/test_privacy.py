"""Privacy settings: private profiles, listening sharing, and people search."""

from tests.test_friends import SONG, make_friends
from tests.test_request_flow import ALBUM, client, register  # noqa: F401

PRIVATE = {"private_profile": True, "share_listening": True, "discoverable": True}


def set_privacy(client, headers, **changes):
    settings = {"private_profile": False, "share_listening": True, "discoverable": True, **changes}
    response = client.put("/api/profiles/me/privacy", json=settings, headers=headers)
    assert response.status_code == 200, response.text
    return response.json()


def review_ids(client, path, headers=None):
    return [r["id"] for r in client.get(path, headers=headers or {}).json()]


def test_privacy_settings_round_trip(client):
    alice = register(client, "alice")
    assert client.get("/api/profiles/me/privacy", headers=alice).json() == {
        "private_profile": False, "share_listening": True, "discoverable": True,
    }
    assert set_privacy(client, alice, private_profile=True) == PRIVATE
    assert client.get("/api/profiles/alice", headers=alice).json()["private_profile"] is True
    # Other people don't see your settings.
    assert "private_profile" not in client.get("/api/profiles/alice").json()
    assert client.get("/api/profiles/me/privacy").status_code == 401


def test_private_profile_is_for_friends_only(client):
    alice, bob, carol = register(client, "alice"), register(client, "bob"), register(client, "carol")
    client.post("/api/profiles/alice/follow", headers=carol)  # carol follows alice but isn't a friend
    make_friends(client, "alice", alice, "bob", bob)
    review = client.post("/api/reviews", json={**ALBUM, "rating": 2, "body": "secret opinion"}, headers=alice).json()
    favorite = {"item_id": ALBUM["item_id"], "title": ALBUM["title"], "artist": ALBUM["artist"], "artwork_url": None}
    client.put("/api/profiles/me", json={"display_name": "Alice", "bio": "hi", "favorite_albums": [favorite]}, headers=alice)
    set_privacy(client, alice, private_profile=True)

    for viewer in (None, carol):  # logged out, and a follower who isn't a friend
        profile = client.get("/api/profiles/alice", headers=viewer or {}).json()
        assert profile["is_private"] and not profile["can_view"]
        assert profile["bio"] == "" and profile["favorite_albums"] == [] and profile["review_count"] is None
        assert profile["display_name"] == "Alice" and profile["friends_count"] == 1
        for path in ("/api/reviews/recent", f"/api/reviews/item/{ALBUM['item_id']}", "/api/reviews/user/alice"):
            assert review["id"] not in review_ids(client, path, viewer)
        assert client.get("/api/profiles/alice/followers", headers=viewer or {}).status_code == 403
    assert client.get("/api/feed", headers=carol).json() == []

    for viewer in (alice, bob):  # herself and a friend
        profile = client.get("/api/profiles/alice", headers=viewer).json()
        assert profile["can_view"] and profile["bio"] == "hi" and profile["review_count"] == 1
        assert review["id"] in review_ids(client, "/api/reviews/user/alice", viewer)
        assert client.get("/api/profiles/alice/followers", headers=viewer).status_code == 200

    # Her rating still counts toward the album's average, anonymously.
    item = client.get(f"/api/catalog/items/{ALBUM['item_id']}").json()
    assert item["review_count"] == 1 and item["avg_rating"] == 2.0

    # Search lists show only the basics for private profiles.
    found = client.get("/api/profiles", params={"q": "alice"}).json()[0]
    assert found["is_private"] and found["bio"] == "" and found["favorite_albums"] == []


def test_hidden_from_search(client):
    alice = register(client, "alice")
    assert [p["username"] for p in client.get("/api/profiles", params={"q": "ali"}).json()] == ["alice"]
    set_privacy(client, alice, discoverable=False)
    assert client.get("/api/profiles", params={"q": "ali"}).json() == []
    # The profile itself still works by direct link.
    assert client.get("/api/profiles/alice").status_code == 200


def test_listening_sharing_off(client):
    alice, bob = register(client, "alice"), register(client, "bob")
    make_friends(client, "alice", alice, "bob", bob)
    client.post("/api/activity/listens", json=SONG, headers=alice)
    assert [a["kind"] for a in client.get("/api/friends/activity", headers=bob).json()] == ["listen"]

    set_privacy(client, alice, share_listening=False)
    # Earlier listens disappear from friends' feeds, and new ones aren't recorded at all.
    assert client.get("/api/friends/activity", headers=bob).json() == []
    other = {**SONG, "item_id": "song-2", "title": "Ivy"}
    assert client.post("/api/activity/listens", json=other, headers=alice).status_code == 204
    set_privacy(client, alice, share_listening=True)
    assert [a["title"] for a in client.get("/api/friends/activity", headers=bob).json()] == ["Nights"]
