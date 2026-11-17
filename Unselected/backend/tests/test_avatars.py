import base64

from tests.test_event_flow import ALBUM, all_events_settled, client, register, wait_for  # noqa: F401

# Smallest valid PNG: 1x1 transparent pixel.
PNG = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR4nGNgYGBgAAAABQABh6FO1AAAAABJRU5ErkJggg=="
)
PNG_URL = "data:image/png;base64," + base64.b64encode(PNG).decode()


def test_avatar_upload_reaches_other_services_through_events(client):
    alice = register(client, "alice")
    bob = register(client, "bob")
    client.post("/api/profiles/alice/follow", headers=bob)
    client.post("/api/reviews", json={**ALBUM, "rating": 4}, headers=alice)
    wait_for(lambda: all_events_settled(client))
    assert client.get("/api/reviews/recent").json()[0]["avatar_url"] is None

    uploaded = client.put("/api/profiles/me/avatar", json={"image": PNG_URL}, headers=alice)
    assert uploaded.status_code == 200, uploaded.text
    url = uploaded.json()["avatar_url"]
    assert url.startswith("/api/profiles/alice/avatar?v=")
    assert client.get("/api/profiles/alice").json()["avatar_url"] == url

    image = client.get(url)
    assert image.status_code == 200
    assert image.headers["content-type"] == "image/png"
    assert image.content == PNG

    # Review and Feed services learn about the new picture from the ProfileUpdated event.
    wait_for(lambda: client.get("/api/reviews/recent").json()[0]["avatar_url"] == url)
    wait_for(lambda: client.get("/api/feed", headers=bob).json()[0]["avatar_url"] == url)

    assert client.delete("/api/profiles/me/avatar", headers=alice).json() == {"avatar_url": None}
    assert client.get("/api/profiles/alice/avatar").status_code == 404
    wait_for(lambda: client.get("/api/reviews/recent").json()[0]["avatar_url"] is None)


def test_avatar_validation(client):
    carol = register(client, "carol")
    assert client.put("/api/profiles/me/avatar", json={"image": PNG_URL}).status_code == 401
    bad = [
        "not a data url",
        "data:image/gif;base64,R0lGODlhAQABAAAAACw=",
        "data:image/jpeg;base64," + base64.b64encode(PNG).decode(),  # PNG bytes labelled as JPEG
    ]
    for image in bad:
        assert client.put("/api/profiles/me/avatar", json={"image": image}, headers=carol).status_code == 422
    too_big = "data:image/png;base64," + base64.b64encode(PNG + b"\0" * 600_000).decode()
    assert client.put("/api/profiles/me/avatar", json={"image": too_big}, headers=carol).status_code == 422
