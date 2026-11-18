import hashlib
from urllib.parse import parse_qs, urlparse

import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from app.services.lastfm_client import PRIVATE_LISTENING, LastfmClient, LastfmError, normalize_scrobble
from tests.test_friends import make_friends
from tests.test_request_flow import register

# Shaped like Last.fm's user.getRecentTracks JSON.
NOW = {
    "name": "Nights", "artist": {"#text": "Frank Ocean"}, "album": {"#text": "Blonde"},
    "image": [{"size": "small", "#text": "https://img/s.jpg"}, {"size": "extralarge", "#text": "https://img/xl.jpg"}],
    "url": "https://www.last.fm/music/Frank+Ocean/_/Nights", "@attr": {"nowplaying": "true"},
}
EARLIER = {
    "name": "Dreams", "artist": {"#text": "Fleetwood Mac"}, "album": {"#text": "Rumours"},
    "image": [{"size": "large", "#text": "https://x/2a96cbd8b46e442fc41c2b86b821562f.png"}],
    "url": "https://www.last.fm/music/Fleetwood+Mac/_/Dreams", "date": {"uts": "1700000000", "#text": "..."},
}


class FakeLastfm(LastfmClient):
    def __init__(self, configured=True):
        super().__init__("key" if configured else "", "secret" if configured else "")
        self.calls = 0
        self.private = set()

    async def get_session(self, token):
        if token != "good-token":
            raise LastfmError("Invalid token", 4)
        return {"name": "AliceFM", "key": "session-key"}

    async def recent_tracks(self, username, limit=20):
        self.calls += 1
        if username in self.private:
            raise LastfmError("Login: User required to be logged in", PRIVATE_LISTENING)
        return [t for t in (normalize_scrobble(NOW), normalize_scrobble(EARLIER)) if t]


@pytest.fixture
def setup(tmp_path):
    fake = FakeLastfm()
    app = create_app(db_path=tmp_path / "t.db", secret="s", preload_charts=False, lastfm=fake)
    with TestClient(app) as client:
        yield client, fake


def connect(client, headers, token="good-token"):
    url = client.post("/api/lastfm/connect", headers=headers).json()["url"]
    assert url.startswith("https://www.last.fm/api/auth/?api_key=key&cb=")
    callback = parse_qs(urlparse(url).query)["cb"][0]
    assert callback.startswith("http://testserver/api/lastfm/callback?state=")
    # Last.fm sends the user back to the callback with a token added.
    return client.get(f"{callback}&token={token}", follow_redirects=False)


def test_normalize_scrobble_and_signature():
    now, earlier = normalize_scrobble(NOW), normalize_scrobble(EARLIER)
    assert now["now_playing"] and now["artwork_url"] == "https://img/xl.jpg" and now["played_at"] is None
    assert not earlier["now_playing"] and earlier["artwork_url"] is None  # placeholder star dropped
    assert earlier["played_at"].startswith("2023-11-14T22:13:20")
    client = LastfmClient("key", "secret")
    params = {"method": "auth.getSession", "token": "t", "api_key": "key", "format": "json"}
    assert client.sign(params) == hashlib.md5(b"api_keykeymethodauth.getSessiontokentsecret").hexdigest()


def test_connect_share_and_disconnect(setup):
    client, _ = setup
    alice = register(client, "alice")
    assert client.get("/api/lastfm/status", headers=alice).json() == {
        "enabled": True, "connected": False, "username": None, "share": True,
    }
    done = connect(client, alice)
    assert done.status_code == 303 and done.headers["location"] == "/settings?lastfm=connected"
    assert client.get("/api/lastfm/status", headers=alice).json()["username"] == "AliceFM"

    assert client.put("/api/lastfm/me", json={"share": False}, headers=alice).json() == {"share": False}
    assert client.get("/api/lastfm/status", headers=alice).json()["share"] is False
    assert client.delete("/api/lastfm", headers=alice).json() == {"connected": False}
    assert client.put("/api/lastfm/me", json={"share": True}, headers=alice).status_code == 409


def test_callback_rejects_bad_state_and_tokens(setup):
    client, _ = setup
    alice = register(client, "alice")
    assert client.get("/api/lastfm/callback?state=forged&token=good-token", follow_redirects=False).headers[
        "location"
    ] == "/settings?lastfm=invalid"
    login_token = alice["Authorization"].split()[1]  # a login token is not a valid state
    assert client.get(f"/api/lastfm/callback?state={login_token}&token=good-token", follow_redirects=False).headers[
        "location"
    ] == "/settings?lastfm=invalid"
    assert connect(client, alice, token="bad").headers["location"] == "/settings?lastfm=failed"


def test_listening_is_for_friends_only(setup):
    client, fake = setup
    alice, bob, carol = register(client, "alice"), register(client, "bob"), register(client, "carol")
    connect(client, alice)
    make_friends(client, "alice", alice, "bob", bob)

    mine = client.get("/api/lastfm/listening/alice", headers=alice).json()
    assert mine["visible"] and mine["now_playing"]["title"] == "Nights"
    assert [t["title"] for t in mine["recent"]] == ["Dreams"]
    assert client.get("/api/lastfm/listening/alice", headers=bob).json()["visible"] is True
    assert client.get("/api/lastfm/listening/alice", headers=carol).json() == {"connected": True, "visible": False}
    assert client.get("/api/lastfm/listening/alice").json() == {"connected": True, "visible": False}
    assert client.get("/api/lastfm/listening/carol", headers=carol).json() == {"connected": False, "visible": False}
    assert fake.calls == 1  # cached for a minute

    # Turning sharing off hides it from friends, but not from yourself.
    client.put("/api/lastfm/me", json={"share": False}, headers=alice)
    assert client.get("/api/lastfm/listening/alice", headers=bob).json()["visible"] is False
    assert client.get("/api/lastfm/listening/alice", headers=alice).json()["visible"] is True


def test_friend_activity_includes_lastfm(setup):
    client, fake = setup
    alice, bob = register(client, "alice"), register(client, "bob")
    connect(client, alice)
    make_friends(client, "alice", alice, "bob", bob)

    feed = client.get("/api/friends/activity", headers=bob).json()
    assert [(a["kind"], a["username"], a["title"]) for a in feed] == [
        ("now_playing", "alice", "Nights"),
        ("scrobble", "alice", "Dreams"),
    ]
    assert feed[1]["url"] == "https://www.last.fm/music/Fleetwood+Mac/_/Dreams"
    assert client.get("/api/friends/activity", headers=alice).json() == []  # not your own

    # With sharing off, Alice's listening leaves Bob's feed.
    assert client.put("/api/lastfm/me", json={"share": False}, headers=alice).status_code == 200
    assert client.get("/api/friends/activity", headers=bob).json() == []


def test_private_listening_reported(setup):
    client, fake = setup
    alice = register(client, "alice")
    fake.private.add("AliceFM")
    connect(client, alice)
    data = client.get("/api/lastfm/listening/alice", headers=alice).json()
    assert data["error"] == "private" and data["recent"] == [] and data["now_playing"] is None


def test_disabled_without_keys(tmp_path):
    app = create_app(db_path=tmp_path / "t.db", secret="s", preload_charts=False, lastfm=FakeLastfm(configured=False))
    with TestClient(app) as client:
        alice = register(client, "alice")
        assert client.get("/api/lastfm/status").json()["enabled"] is False
        assert client.post("/api/lastfm/connect", headers=alice).status_code == 503
        assert client.get("/api/friends/activity", headers=alice).json() == []
