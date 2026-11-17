import sqlite3

from app import config, manage
from app.db import Database
from app.security import CurrentUser, TokenSigner
from app.services.auth_service import ensure_users_table
from tests.test_event_flow import admin, client, register, wait_for  # noqa: F401

MONITOR_ROUTES = ["/api/events", "/api/events/subscriptions", "/api/events/stats"]


def login(client, username, password="secret123"):
    response = client.post("/api/auth/login", json={"username": username, "password": password})
    assert response.status_code == 200, response.text
    return response.json()


def test_test_admin_account(client):
    session = login(client, "replayd_admin", "replayd_admin")
    assert session["user"]["is_admin"] is True
    # It gets a profile through the normal UserRegistered event.
    wait_for(lambda: client.get("/api/profiles/replayd_admin").status_code == 200)
    # The old built-in "admin" account no longer exists, and the name grants nothing.
    assert client.post("/api/auth/login", json={"username": "admin", "password": "admin"}).status_code == 401
    assert client.post("/api/auth/register", json={"username": "admin", "password": "secret123"}).json()["user"]["is_admin"] is False


def test_event_monitor_is_admin_only(client):
    regular = register(client, "regular")
    assert client.get("/api/auth/me", headers=regular).json()["is_admin"] is False
    for route in MONITOR_ROUTES:
        assert client.get(route).status_code == 401
        assert client.get(route, headers=regular).status_code == 403
        assert client.get(route, headers=admin(client)).status_code == 200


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
    forged = TokenSigner("not-the-server-secret").issue(CurrentUser(id=1, username="replayd_admin", is_admin=True))
    assert client.get("/api/events", headers={"Authorization": f"Bearer {forged}"}).status_code == 401
