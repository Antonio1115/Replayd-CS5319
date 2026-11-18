import re
import time

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from pydantic import BaseModel, Field

from app.db import Database, IntegrityError, utc_now
from app.security import (
    SESSION_COOKIE,
    SESSION_TTL_SECONDS,
    CurrentUser,
    RateLimiter,
    client_ip,
    hash_password,
    hash_session_id,
    needs_rehash,
    new_session_id,
    session_token,
    verify_password,
)
from app.services.base import Service
from app.services.profile_service import ProfileService

USERNAME_PATTERN = re.compile(r"^[A-Za-z0-9_]{3,20}$")
MIN_PASSWORD_LENGTH = 8

# Limits on guessing passwords and creating accounts. In memory, so they apply per server process.
FAILED_LOGINS_PER_ACCOUNT = 5  # per username and computer, per 15 minutes
FAILED_LOGINS_PER_COMPUTER = 20  # across all usernames, per 15 minutes
SIGNUPS_PER_COMPUTER = 10  # per hour


class Credentials(BaseModel):
    username: str = Field(min_length=3, max_length=20)
    password: str = Field(min_length=MIN_PASSWORD_LENGTH, max_length=128)


class LoginRequest(BaseModel):
    # Password rules apply when signing up, not when logging in (older accounts may predate them).
    username: str = Field(min_length=1, max_length=20)
    password: str = Field(min_length=1, max_length=128)


def ensure_users_table(db: Database) -> None:
    """Create the users and sessions tables, or add columns to a database made before they existed."""
    db.executescript(
        """
        CREATE TABLE IF NOT EXISTS users (
            id            {id},
            username      TEXT NOT NULL,
            password_hash TEXT NOT NULL,
            is_admin      INTEGER NOT NULL DEFAULT 0,
            created_at    TEXT NOT NULL
        );
        -- Usernames are unique regardless of case ("Alice" and "alice" are the same person).
        CREATE UNIQUE INDEX IF NOT EXISTS idx_users_username ON users (lower(username));
        CREATE TABLE IF NOT EXISTS sessions (
            id_hash    TEXT PRIMARY KEY,
            user_id    INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            created_at TEXT NOT NULL,
            expires_at {real} NOT NULL
        );
        CREATE INDEX IF NOT EXISTS idx_sessions_user ON sessions (user_id);
        """
    )
    for column, definition in (
        ("is_admin", "INTEGER NOT NULL DEFAULT 0"),
        ("suspended_at", "TEXT"),  # set by moderators; suspended accounts can't log in
        ("suspended_reason", "TEXT"),
    ):
        if not db.has_column("users", column):
            with db.connect() as conn:
                conn.execute(f"ALTER TABLE users ADD COLUMN {column} {definition}")


def set_admin(db: Database, username: str, is_admin: bool) -> bool:
    """Grant or remove admin access. Returns False if the user does not exist."""
    with db.connect() as conn:
        return (
            conn.execute(
                "UPDATE users SET is_admin = ? WHERE lower(username) = lower(?)", (int(is_admin), username)
            ).rowcount
            == 1
        )


def list_admins(db: Database) -> list[str]:
    with db.read() as conn:
        return [r["username"] for r in conn.execute("SELECT username FROM users WHERE is_admin = 1 ORDER BY username")]


class AuthService(Service):
    name = "auth"

    def __init__(self, *args, profiles: ProfileService, admin: tuple[str, str] | None = None, **kwargs):
        super().__init__(*args, **kwargs)
        self.profiles = profiles  # direct dependency: sign-up creates the profile
        self.bootstrap_admin = admin
        self.login_attempts = RateLimiter(FAILED_LOGINS_PER_ACCOUNT, 15 * 60)
        self.login_attempts_by_ip = RateLimiter(FAILED_LOGINS_PER_COMPUTER, 15 * 60)
        self.signups = RateLimiter(SIGNUPS_PER_COMPUTER, 60 * 60)

    def init_schema(self) -> None:
        ensure_users_table(self.db)

    def seed(self) -> None:
        """Create the admin account named by REPLAYD_ADMIN_USERNAME / REPLAYD_ADMIN_PASSWORD, if set.
        There is no built-in admin with a default password."""
        if not self.bootstrap_admin:
            return
        username, password = self.bootstrap_admin
        with self.db.connect() as conn:
            existing = conn.execute("SELECT id FROM users WHERE lower(username) = lower(?)", (username,)).fetchone()
            if existing:
                conn.execute("UPDATE users SET is_admin = 1 WHERE id = ?", (existing["id"],))
                return
            created_at = utc_now()
            user_id = conn.execute(
                "INSERT INTO users (username, password_hash, is_admin, created_at) VALUES (?, ?, 1, ?) RETURNING id",
                (username, hash_password(password), created_at),
            ).fetchone()["id"]
            # Same transaction as a normal sign-up: the account and its profile exist together.
            self.profiles.create_profile(conn, user_id, username, created_at)

    # ---- called directly by the Moderation service, inside its transaction --------------

    @staticmethod
    def set_suspended(conn, user_id: int, reason: str | None) -> None:
        """Suspend an account (with a reason) or lift the suspension (reason None). Suspending also
        ends every session, so the person is logged out everywhere at once."""
        conn.execute(
            "UPDATE users SET suspended_at = ?, suspended_reason = ? WHERE id = ?",
            (utc_now() if reason is not None else None, reason, user_id),
        )
        if reason is not None:
            conn.execute("DELETE FROM sessions WHERE user_id = ?", (user_id,))

    # ---- sessions ----------------------------------------------------------------------

    @staticmethod
    def _user(row) -> CurrentUser:
        return CurrentUser(id=row["id"], username=row["username"], is_admin=bool(row["is_admin"]))

    @staticmethod
    def _public(user: CurrentUser) -> dict:
        return {"id": user.id, "username": user.username, "is_admin": user.is_admin}

    def _start_session(self, conn, user: CurrentUser, request: Request, response: Response) -> dict:
        session_id = new_session_id()
        conn.execute(
            "INSERT INTO sessions (id_hash, user_id, created_at, expires_at) VALUES (?, ?, ?, ?)",
            (hash_session_id(session_id), user.id, utc_now(), time.time() + SESSION_TTL_SECONDS),
        )
        # Expired sessions are cleaned up whenever someone logs in.
        conn.execute("DELETE FROM sessions WHERE expires_at < ?", (time.time(),))
        token = self.auth.signer.issue_session(session_id)
        response.set_cookie(
            SESSION_COOKIE,
            token,
            max_age=SESSION_TTL_SECONDS,
            httponly=True,  # page scripts can't read it
            samesite="lax",  # not sent with requests from other sites' forms
            secure=request.url.scheme == "https",  # only over HTTPS once deployed
            path="/",
        )
        # The token is also returned for API clients; the web app relies on the cookie.
        return {"token": token, "user": self._public(user)}

    @staticmethod
    def _clear_cookie(response: Response) -> None:
        response.delete_cookie(SESSION_COOKIE, path="/")

    # ---- actions -----------------------------------------------------------------------

    def register(self, username: str, password: str, request: Request, response: Response) -> dict:
        ip = client_ip(request)
        if wait := self.signups.retry_after(ip):
            raise HTTPException(429, "Too many new accounts from this computer. Try again later.",
                                headers={"Retry-After": str(wait)})
        if not USERNAME_PATTERN.match(username):
            raise HTTPException(422, "Username may only contain letters, numbers and underscores")
        if password.lower() == username.lower():
            raise HTTPException(422, "Password can't be the same as your username")
        created_at = utc_now()
        try:
            with self.db.connect() as conn:
                user_id = conn.execute(
                    "INSERT INTO users (username, password_hash, created_at) VALUES (?, ?, ?) RETURNING id",
                    (username, hash_password(password), created_at),
                ).fetchone()["id"]
                # Same transaction: the account and its profile exist together or not at all.
                self.profiles.create_profile(conn, user_id, username, created_at)
                session = self._start_session(conn, CurrentUser(id=user_id, username=username), request, response)
        except IntegrityError:
            raise HTTPException(status.HTTP_409_CONFLICT, "Username is already taken")
        self.signups.hit(ip)
        return session

    def login(self, username: str, password: str, request: Request, response: Response) -> dict:
        ip = client_ip(request)
        account_key = f"{username.lower()}|{ip}"
        wait = max(self.login_attempts.retry_after(account_key), self.login_attempts_by_ip.retry_after(ip))
        if wait:
            raise HTTPException(429, f"Too many failed logins. Try again in {max(1, wait // 60)} min.",
                                headers={"Retry-After": str(wait)})
        with self.db.connect() as conn:
            row = conn.execute(
                "SELECT id, username, is_admin, password_hash, suspended_at FROM users WHERE lower(username) = lower(?)",
                (username,),
            ).fetchone()
            if row is None or not verify_password(password, row["password_hash"]):
                self.login_attempts.hit(account_key)
                self.login_attempts_by_ip.hit(ip)
                raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid username or password")
            if row["suspended_at"]:
                raise HTTPException(status.HTTP_403_FORBIDDEN, "This account has been suspended.")
            if needs_rehash(row["password_hash"]):  # upgrade older, weaker hashes while we have the password
                conn.execute("UPDATE users SET password_hash = ? WHERE id = ?", (hash_password(password), row["id"]))
            self.login_attempts.reset(account_key)
            return self._start_session(conn, self._user(row), request, response)

    def end_sessions(self, request: Request, response: Response, everywhere: bool) -> None:
        token, _ = session_token(request)
        session_id = self.auth.signer.session_id(token) if token else None
        if session_id:
            with self.db.connect() as conn:
                if everywhere:
                    conn.execute(
                        "DELETE FROM sessions WHERE user_id = (SELECT user_id FROM sessions WHERE id_hash = ?)",
                        (hash_session_id(session_id),),
                    )
                else:
                    conn.execute("DELETE FROM sessions WHERE id_hash = ?", (hash_session_id(session_id),))
        self._clear_cookie(response)

    def routes(self) -> APIRouter:
        api = APIRouter(prefix="/api/auth", tags=["auth"])

        @api.post("/register", status_code=status.HTTP_201_CREATED)
        def register(creds: Credentials, request: Request, response: Response):
            return self.register(creds.username, creds.password, request, response)

        @api.post("/login")
        def login(creds: LoginRequest, request: Request, response: Response):
            return self.login(creds.username, creds.password, request, response)

        @api.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
        def logout(request: Request, response: Response, _: CurrentUser | None = Depends(self.auth.optional)):
            """End this session. The token stops working right away, even if someone copied it."""
            self.end_sessions(request, response, everywhere=False)

        @api.post("/logout-all", status_code=status.HTTP_204_NO_CONTENT)
        def logout_everywhere(request: Request, response: Response, _: CurrentUser = Depends(self.auth.required)):
            """End every session for this account, on all devices."""
            self.end_sessions(request, response, everywhere=True)

        @api.get("/me")
        def me(user: CurrentUser = Depends(self.auth.required)):
            return self._public(user)

        return api
