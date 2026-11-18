"""Reports, and what admins can do about them."""

from tests.test_admin import admin, login
from tests.test_request_flow import ALBUM, client, register  # noqa: F401


def review(client, headers, rating=4, body="Great"):
    response = client.post("/api/reviews", json={**ALBUM, "rating": rating, "body": body}, headers=headers)
    assert response.status_code == 201, response.text
    return response.json()


def item(client):
    return client.get(f"/api/catalog/items/{ALBUM['item_id']}").json()


def test_reports_are_grouped_and_admin_only(client):
    alice, bob, cara = register(client, "alice"), register(client, "bob"), register(client, "cara")
    spam = review(client, alice, body="buy followers at example.com")

    for who, reason in ((bob, "spam"), (cara, "spam")):
        sent = client.post("/api/reports", json={"target_type": "review", "review_id": spam["id"], "reason": reason}, headers=who)
        assert sent.status_code == 201
    # Reporting the same thing again doesn't add another report.
    client.post("/api/reports", json={"target_type": "review", "review_id": spam["id"], "reason": "other"}, headers=bob)
    client.post("/api/reports", json={"target_type": "user", "username": "alice", "reason": "spam", "note": "bot?"}, headers=bob)

    assert client.get("/api/moderation/reports", headers=bob).status_code == 403
    groups = client.get("/api/moderation/reports", headers=admin(client)).json()
    assert [(g["target_type"], g["report_count"]) for g in groups] == [("review", 2), ("user", 1)]
    assert groups[0]["reasons"] == {"spam": 2} and groups[0]["review"]["body"].startswith("buy followers")
    assert groups[1]["user"]["username"] == "alice" and groups[1]["reports"][0]["note"] == "bot?"


def test_you_cant_report_yourself(client):
    alice = register(client, "alice")
    mine = review(client, alice)
    assert client.post("/api/reports", json={"target_type": "review", "review_id": mine["id"], "reason": "spam"}, headers=alice).status_code == 400
    assert client.post("/api/reports", json={"target_type": "user", "username": "alice", "reason": "spam"}, headers=alice).status_code == 400
    assert client.post("/api/reports", json={"target_type": "review", "reason": "spam"}, headers=alice).status_code == 422


def test_hidden_review_disappears_but_its_author_still_sees_it(client):
    alice, bob = register(client, "alice"), register(client, "bob")
    client.post("/api/profiles/alice/follow", headers=bob)
    review(client, bob, rating=5)
    bad = review(client, alice, rating=1, body="nasty")
    assert item(client)["review_count"] == 2
    client.post("/api/reports", json={"target_type": "review", "review_id": bad["id"], "reason": "harassment"}, headers=bob)

    hidden = client.post(f"/api/moderation/reviews/{bad['id']}/hide", json={"reason": "harassment"}, headers=admin(client))
    assert hidden.status_code == 200 and hidden.json()["hidden"] is True

    # Gone for everyone else, and out of the average...
    assert bad["id"] not in [r["id"] for r in client.get("/api/reviews/recent").json()]
    assert bad["id"] not in [r["id"] for r in client.get("/api/feed", headers=bob).json()]
    assert item(client)["review_count"] == 1 and item(client)["avg_rating"] == 5.0
    assert client.get("/api/profiles/alice").json()["review_count"] == 0
    # ...but the author sees it, marked as hidden.
    own = client.get("/api/reviews/user/alice", headers=alice).json()
    assert [(r["id"], r["hidden"]) for r in own] == [(bad["id"], True)]
    # Acting on it closes its reports, and it's in the log and the hidden list.
    a = admin(client)
    assert client.get("/api/moderation/reports", headers=a).json() == []
    assert client.get("/api/moderation/log", headers=a).json()[0]["action"] == "hide_review"
    assert [r["id"] for r in client.get("/api/moderation/hidden", headers=a).json()["reviews"]] == [bad["id"]]

    client.post(f"/api/moderation/reviews/{bad['id']}/unhide", json={}, headers=a)
    assert item(client)["review_count"] == 2 and item(client)["avg_rating"] == 3.0


def test_suspended_account_is_logged_out_and_hidden(client):
    alice, bob = register(client, "alice"), register(client, "bob")
    review(client, alice, rating=1)
    review(client, bob, rating=5)
    a = admin(client)

    assert client.post("/api/moderation/users/alice/suspend", json={"reason": "spam"}, headers=a).json()["suspended"] is True
    assert client.get("/api/auth/me", headers=alice).status_code == 401  # every session ended
    assert client.post("/api/auth/login", json={"username": "alice", "password": "secret123"}).status_code == 403
    assert client.get("/api/profiles/alice").status_code == 404
    assert client.get("/api/profiles/alice", headers=a).json()["suspended"] is True  # admins can still look
    assert client.get("/api/profiles", params={"q": "ali"}).json() == []
    assert [r["username"] for r in client.get("/api/reviews/recent").json()] == ["bob"]
    assert item(client)["review_count"] == 1 and item(client)["avg_rating"] == 5.0

    client.post("/api/moderation/users/alice/unsuspend", json={}, headers=a)
    login(client, "alice")
    assert item(client)["review_count"] == 2


def test_admins_cant_suspend_themselves_or_other_admins(client):
    a = admin(client)
    assert client.post("/api/moderation/users/replayd_admin/suspend", json={}, headers=a).status_code == 400


def test_reset_profile_and_dismiss(client):
    alice, bob = register(client, "alice"), register(client, "bob")
    client.put("/api/profiles/me", json={"display_name": "Buy Stuff", "bio": "spam link", "favorite_albums": []}, headers=alice)
    client.post("/api/reports", json={"target_type": "user", "username": "alice", "reason": "spam"}, headers=bob)
    a = admin(client)

    client.post("/api/moderation/users/alice/reset-profile", json={"reason": "spam bio"}, headers=a)
    profile = client.get("/api/profiles/alice").json()
    assert (profile["display_name"], profile["bio"]) == ("alice", "")

    target = client.get("/api/profiles/bob").json()["user_id"]
    client.post("/api/reports", json={"target_type": "user", "username": "bob", "reason": "other"}, headers=alice)
    assert client.post("/api/moderation/reports/dismiss", json={"target_type": "user", "target_id": target}, headers=a).json() == {"dismissed": 1}
    assert client.get("/api/moderation/reports", headers=a).json() == []


def test_deleting_an_account_with_a_hidden_review_keeps_averages_right(client):
    alice, bob = register(client, "alice"), register(client, "bob")
    bad = review(client, alice, rating=1)
    review(client, bob, rating=5)
    client.post(f"/api/moderation/reviews/{bad['id']}/hide", json={}, headers=admin(client))
    assert client.request("DELETE", "/api/account", json={"password": "secret123"}, headers=alice).status_code == 204
    assert item(client)["review_count"] == 1 and item(client)["avg_rating"] == 5.0
