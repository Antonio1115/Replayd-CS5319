import sqlite3

from app import config, manage
from app.db import Database
from app.security import TokenSigner
from app.services.auth_service import ensure_users_table
from tests.test_request_flow import ADMIN_PASSWORD, ALBUM, client, register  # noqa: F401

MONITOR_ROUTES = ["/api/monitor/requests", "/api/monitor/stats"]


def login(client, username, password="secret123"):
    response = client.post("/api/auth/login", json={"username": username, "password": password})
    assert response.status_code == 200, response.text
    client.cookies.clear()  # tests authenticate with explicit headers
    return response.json()


def admin(client):
    return {"Authorization": f"Bearer {login(client, 'replayd_admin', ADMIN_PASSWORD)['token']}"}


def test_test_admin_account_has_a_profile(client):
    assert login(client, "replayd_admin", ADMIN_PASSWORD)["user"]["is_admin"] is True
    # Created in the same transaction as the account, so it exists right away.
    assert client.get("/api/profiles/replayd_admin").status_code == 200


def test_server_monitor_is_admin_only(client):
    regular = register(client, "regular")
    assert client.get("/api/auth/me", headers=regular).json()["is_admin"] is False
    for route in MONITOR_ROUTES:
        assert client.get(route).status_code == 401
        assert client.get(route, headers=regular).status_code == 403
        assert client.get(route, headers=admin(client)).status_code == 200


def test_server_monitor_records_requests(client):
    alice = register(client, "alice")
    client.post("/api/reviews", json={**ALBUM, "rating": 4}, headers=alice)
    client.get("/api/profiles/nobody")

    recent = client.get("/api/monitor/requests", headers=admin(client)).json()
    review = next(r for r in recent if r["route"] == "/api/reviews" and r["method"] == "POST")
    assert review["service"] == "review" and review["status"] == 201 and review["user"] == "alice"
    assert review["duration_ms"] >= 0

    stats = client.get("/api/monitor/stats", headers=admin(client)).json()
    profile_row = next(e for e in stats["endpoints"] if e["route"] == "/api/profiles/{username}")
    assert profile_row["service"] == "profile" and profile_row["errors"] == 1
    # The monitor doesn't log its own requests.
    assert not any(e["route"].startswith("/api/monitor") for e in stats["endpoints"])


def test_manage_command_grants_and_removes_admin(client, monkeypatch, capsys):
    monkeypatch.setattr(config, "DB_PATH", client.app_db_path)
    register(client, "alice")
    assert manage.main(["make-admin", "alice"]) == 0
    assert login(client, "alice")["user"]["is_admin"] is True
    manage.main(["list-admins"])
    assert capsys.readouterr().out.split()[-2:] == ["alice", "replayd_admin"]
    assert manage.main(["remove-admin", "alice"]) == 0
    assert login(client, "alice")["user"]["is_admin"] is False
    assert manage.main(["make-admin", "nobody"]) == 1


def test_old_database_gets_admin_column(tmp_path):
    path = tmp_path / "old.db"
    with sqlite3.connect(path) as conn:
        conn.execute(
            "CREATE TABLE users (id INTEGER PRIMARY KEY AUTOINCREMENT, username TEXT NOT NULL UNIQUE COLLATE NOCASE, "
            "password_hash TEXT NOT NULL, created_at TEXT NOT NULL)"
        )
        conn.execute("INSERT INTO users (username, password_hash, created_at) VALUES ('old', 'x$y', 'now')")
    ensure_users_table(Database(path))
    with sqlite3.connect(path) as conn:
        assert conn.execute("SELECT username, is_admin FROM users").fetchall() == [("old", 0)]


def test_admin_flag_cannot_be_forged(client):
    forged = TokenSigner("not-the-server-secret").issue_session("made-up-session")
    assert client.get("/api/monitor/stats", headers={"Authorization": f"Bearer {forged}"}).status_code == 401
