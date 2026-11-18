"""Mutual friends and the friend activity feed. Like every request in this build, each change is
visible as soon as the request returns."""

from tests.test_request_flow import ALBUM, client, register  # noqa: F401

SONG = {"item_id": "song-1", "item_type": "song", "title": "Nights", "artist": "Frank Ocean",
        "album_title": "Blonde", "artwork_url": None}


def status_of(client, viewer, username):
    return client.get(f"/api/profiles/{username}", headers=viewer).json()["friendship"]


def make_friends(client, a_name, a, b_name, b):
    assert client.post(f"/api/friends/{b_name}", headers=a).json() == {"status": "outgoing"}
    assert client.post(f"/api/friends/{a_name}/accept", headers=b).json() == {"status": "friends"}


def test_request_accept_and_remove(client):
    alice, bob = register(client, "alice"), register(client, "bob")

    assert status_of(client, alice, "bob") == "none"
    assert client.post("/api/friends/bob", headers=alice).json() == {"status": "outgoing"}
    assert status_of(client, alice, "bob") == "outgoing"
    assert status_of(client, bob, "alice") == "incoming"
    assert [p["username"] for p in client.get("/api/friends/requests", headers=bob).json()["incoming"]] == ["alice"]
    assert [p["username"] for p in client.get("/api/friends/requests", headers=alice).json()["outgoing"]] == ["bob"]

    # Sending again changes nothing; only the receiver can accept.
    assert client.post("/api/friends/bob", headers=alice).json() == {"status": "outgoing"}
    assert client.post("/api/friends/bob/accept", headers=alice).status_code == 409

    assert client.post("/api/friends/alice/accept", headers=bob).json() == {"status": "friends"}
    assert status_of(client, alice, "bob") == status_of(client, bob, "alice") == "friends"
    assert client.get("/api/profiles/alice").json()["friends_count"] == 1
    assert [p["username"] for p in client.get("/api/friends", headers=alice).json()] == ["bob"]
    assert client.get("/api/friends/requests", headers=bob).json() == {"incoming": [], "outgoing": []}

    # Unfriending removes it for both people.
    assert client.delete("/api/friends/alice", headers=bob).json() == {"status": "none"}
    assert status_of(client, alice, "bob") == "none"
    assert client.get("/api/friends", headers=alice).json() == []


def test_crossed_requests_become_friends_and_decline(client):
    alice, bob, carol = register(client, "alice"), register(client, "bob"), register(client, "carol")
    client.post("/api/friends/bob", headers=alice)
    # Bob sending a request back to Alice accepts hers.
    assert client.post("/api/friends/alice", headers=bob).json() == {"status": "friends"}

    client.post("/api/friends/carol", headers=alice)
    assert client.delete("/api/friends/alice", headers=carol).json() == {"status": "none"}  # declined
    assert status_of(client, alice, "carol") == "none"


def test_friend_rules(client):
    alice = register(client, "alice")
    assert client.post("/api/friends/alice", headers=alice).status_code == 400
    assert client.post("/api/friends/nobody", headers=alice).status_code == 404
    assert client.post("/api/friends/alice").status_code == 401
    assert client.get("/api/friends/activity").status_code == 401


def test_activity_feed_shows_only_friends(client):
    alice, bob, carol = register(client, "alice"), register(client, "bob"), register(client, "carol")
    make_friends(client, "alice", alice, "bob", bob)

    # Bob reviews, adds a Top 4 album, and plays a preview. Carol (not a friend) reviews too.
    client.post("/api/reviews", json={**ALBUM, "rating": 5, "body": "Classic"}, headers=bob)
    favorite = {"item_id": ALBUM["item_id"], "title": ALBUM["title"], "artist": ALBUM["artist"], "artwork_url": None}
    client.put("/api/profiles/me", json={"display_name": "Bob", "bio": "", "favorite_albums": [favorite]}, headers=bob)
    assert client.post("/api/activity/listens", json=SONG, headers=bob).status_code == 204
    client.post("/api/reviews", json={**ALBUM, "rating": 1}, headers=carol)

    feed = client.get("/api/friends/activity", headers=alice).json()
    assert [(a["kind"], a["username"]) for a in feed] == [("listen", "bob"), ("top4", "bob"), ("review", "bob")]
    assert feed[0]["title"] == "Nights" and feed[0]["album_title"] == "Blonde"
    assert feed[2]["rating"] == 5 and feed[2]["body"] == "Classic"
    # Carol's activity is hidden, and so is your own.
    assert client.get("/api/friends/activity", headers=bob).json() == []

    # Saving the same Top 4 again doesn't add another entry; replaying soon after doesn't either.
    client.put("/api/profiles/me", json={"display_name": "Bob", "bio": "", "favorite_albums": [favorite]}, headers=bob)
    client.post("/api/activity/listens", json=SONG, headers=bob)
    assert len(client.get("/api/friends/activity", headers=alice).json()) == 3

    # After unfriending, the activity disappears.
    client.delete("/api/friends/bob", headers=alice)
    assert client.get("/api/friends/activity", headers=alice).json() == []
