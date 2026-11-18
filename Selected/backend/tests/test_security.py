"""Login security: cookie sessions, logout, rate limits, password rules and hashing, headers."""

import pytest
from fastapi.testclient import TestClient

from app import security
from app.main import create_app
from app.security import hash_session_id
from tests.test_request_flow import ALBUM

CSRF = {"X-Requested-With": "replayd"}


@pytest.fixture
def browser(tmp_path):
    """A test client that behaves like a browser: it keeps cookies and sends no Authorization header."""
    app = create_app(db_path=tmp_path / "t.db", secret="s", preload_charts=False)
    with TestClient(app) as client:
        client.db_path = tmp_path / "t.db"
        yield client


def sign_up(client, username="alice", password="secret123"):
    response = client.post("/api/auth/register", json={"username": username, "password": password})
    assert response.status_code == 201, response.text
    return response


def test_session_cookie_is_httponly_and_lax(browser):
    cookie = sign_up(browser).headers["set-cookie"].lower()
    assert "replayd_session=" in cookie and "httponly" in cookie and "samesite=lax" in cookie
    assert "secure" not in cookie  # plain http locally; secure is added over https
    assert browser.get("/api/auth/me").json()["username"] == "alice"


def test_cookie_requests_that_change_data_need_the_header(browser):
    sign_up(browser)
    review = {**ALBUM, "rating": 4}
    assert browser.post("/api/reviews", json=review).status_code == 403  # e.g. a form on another site
    assert browser.post("/api/reviews", json=review, headers=CSRF).status_code == 201


def test_logout_ends_the_session_for_good(browser):
    token = sign_up(browser).json()["token"]
    assert browser.post("/api/auth/logout", headers=CSRF).status_code == 204
    assert browser.get("/api/auth/me").status_code == 401
    # Even a copied token stops working: the session is gone from the database.
    assert browser.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"}).status_code == 401


def test_logout_everywhere(browser):
    phone = sign_up(browser).json()["token"]
    laptop = browser.post("/api/auth/login", json={"username": "alice", "password": "secret123"}).json()["token"]
    assert browser.post("/api/auth/logout-all", headers={"Authorization": f"Bearer {laptop}"}).status_code == 204
    for token in (phone, laptop):
        assert browser.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"}).status_code == 401


def test_sessions_are_stored_hashed(browser):
    token = sign_up(browser).json()["token"]
    session_id = security.TokenSigner("s").session_id(token)
    with browser.app.state.db.read() as conn:
        stored = [r["id_hash"] for r in conn.execute("SELECT id_hash FROM sessions")]
    assert stored == [hash_session_id(session_id)] and session_id not in stored


def test_failed_logins_are_limited(browser):
    sign_up(browser)
    sign_up(browser, "bob")
    bad = {"username": "alice", "password": "wrong-password"}
    for _ in range(5):
        assert browser.post("/api/auth/login", json=bad).status_code == 401
    blocked = browser.post("/api/auth/login", json={"username": "alice", "password": "secret123"})
    assert blocked.status_code == 429 and int(blocked.headers["Retry-After"]) > 0
    # Another account isn't locked by someone guessing alice's password.
    assert browser.post("/api/auth/login", json={"username": "bob", "password": "secret123"}).status_code == 200


def test_signups_are_limited(browser):
    for i in range(10):
        sign_up(browser, f"user{i}")
    assert browser.post("/api/auth/register", json={"username": "user10", "password": "secret123"}).status_code == 429


def test_password_rules(browser):
    short = browser.post("/api/auth/register", json={"username": "alice", "password": "short7!"})
    assert short.status_code == 422
    same = browser.post("/api/auth/register", json={"username": "alice", "password": "ALICE"})
    assert same.status_code == 422
    same_long = browser.post("/api/auth/register", json={"username": "alicealice", "password": "AliceAlice"})
    assert same_long.status_code == 422


def test_old_password_hashes_are_upgraded_on_login(browser, monkeypatch):
    sign_up(browser)
    monkeypatch.setattr(security, "PBKDF2_ITERATIONS", 300_000)  # stronger than the old 200,000
    legacy_salt = "00" * 16
    import hashlib

    legacy = f"{legacy_salt}${hashlib.pbkdf2_hmac('sha256', b'secret123', bytes(16), 200_000).hex()}"
    with browser.app.state.db.connect() as conn:
        conn.execute("UPDATE users SET password_hash = ?", (legacy,))
    assert browser.post("/api/auth/login", json={"username": "alice", "password": "secret123"}).status_code == 200
    with browser.app.state.db.read() as conn:
        upgraded = conn.execute("SELECT password_hash FROM users").fetchone()["password_hash"]
    assert upgraded.startswith(f"pbkdf2_sha256${security.PBKDF2_ITERATIONS}$")
    assert security.verify_password("secret123", upgraded) and not security.verify_password("nope", upgraded)


def test_no_default_admin(browser):
    assert browser.post("/api/auth/login", json={"username": "replayd_admin", "password": "replayd_admin"}).status_code == 401


def test_admin_from_settings_and_existing_user_promoted(tmp_path):
    path = tmp_path / "t.db"
    with TestClient(create_app(db_path=path, secret="s", preload_charts=False)) as client:
        sign_up(client, "carol")
    with TestClient(create_app(db_path=path, secret="s", preload_charts=False, admin=("carol", "ignored-pass"))) as client:
        # An existing account is made an admin; its password is left alone.
        login = client.post("/api/auth/login", json={"username": "carol", "password": "secret123"})
        assert login.json()["user"]["is_admin"] is True
    with TestClient(create_app(db_path=tmp_path / "u.db", secret="s", preload_charts=False, admin=("boss", "long-password-1"))) as client:
        assert client.post("/api/auth/login", json={"username": "boss", "password": "long-password-1"}).json()["user"]["is_admin"]
        assert client.get("/api/profiles/boss").status_code == 200  # created with a profile


def test_security_headers(browser):
    headers = browser.get("/api/health").headers
    assert headers["x-frame-options"] == "DENY"
    assert headers["x-content-type-options"] == "nosniff"
    assert "frame-ancestors 'none'" in headers["content-security-policy"]
    assert "strict-transport-security" not in headers  # only over https
    https = browser.get("https://testserver/api/health").headers
    assert https["strict-transport-security"].startswith("max-age=")
