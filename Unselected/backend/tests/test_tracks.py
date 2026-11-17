import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from app.services.itunes_client import ITunesClient


def track(track_id, number, title, preview=True):
    return {
        "wrapperType": "track", "kind": "song", "trackId": track_id, "trackName": title, "artistName": "Fleetwood Mac",
        "collectionName": "Rumours", "trackNumber": number, "discNumber": 1, "trackTimeMillis": 200000,
        "previewUrl": f"https://audio.example/{track_id}.m4a" if preview else None,
        "trackViewUrl": f"https://music.apple.com/us/song/{track_id}",
    }


class FakeITunes(ITunesClient):
    def __init__(self):
        super().__init__()
        self.lookups = 0

    async def lookup(self, itunes_id, entity=None):
        self.lookups += 1
        if itunes_id == "100" and entity == "song":
            collection = {"wrapperType": "collection", "collectionId": 100, "collectionName": "Rumours",
                          "artistName": "Fleetwood Mac", "collectionViewUrl": "https://music.apple.com/us/album/100"}
            # Out of order on purpose: the tracklist must come back sorted.
            return [collection, track(2, 2, "Dreams"), track(1, 1, "Second Hand News", preview=False)]
        if itunes_id == "2":
            return [track(2, 2, "Dreams")]
        return []


@pytest.fixture
def app_parts(tmp_path):
    itunes = FakeITunes()
    app = create_app(db_path=tmp_path / "t.db", secret="s", event_delay_ms=0, preload_charts=False, itunes=itunes)
    with TestClient(app) as client:
        yield client, itunes


def test_album_tracklist_with_previews(app_parts):
    client, itunes = app_parts
    data = client.get("/api/catalog/items/album-100/tracks").json()
    assert data["apple_url"] == "https://music.apple.com/us/album/100"
    assert [t["title"] for t in data["tracks"]] == ["Second Hand News", "Dreams"]
    assert data["tracks"][0]["preview_url"] is None
    assert data["tracks"][1]["preview_url"] == "https://audio.example/2.m4a"
    # Tracks become catalog items, so each can be opened and reviewed.
    assert client.get("/api/catalog/items/song-2").json()["title"] == "Dreams"
    # Cached: a second request doesn't call iTunes again.
    client.get("/api/catalog/items/album-100/tracks")
    assert itunes.lookups == 1

    song = client.get("/api/catalog/items/song-2/tracks").json()
    assert song["apple_url"] == "https://music.apple.com/us/song/2" and len(song["tracks"]) == 1
    assert client.get("/api/catalog/items/album-999/tracks").status_code == 404
    assert client.get("/api/catalog/items/nonsense/tracks").status_code == 404
