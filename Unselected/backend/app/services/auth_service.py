import re
import sqlite3

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field

from app.db import Database
from app.events import EventType, utc_now
from app.security import CurrentUser, hash_password, verify_password
from app.services.base import Service

USERNAME_PATTERN = re.compile(r"^[A-Za-z0-9_]{3,20}$")

# Test admin account created on first startup so the Events monitor can be tried without setup.
# A real deployment would not ship a default password; it would create admins with `app.manage`.
TEST_ADMIN_USERNAME = "replayd_admin"
TEST_ADMIN_PASSWORD = "replayd_admin"


class Credentials(BaseModel):
    username: str = Field(min_length=3, max_length=20)
    password: str = Field(min_length=6, max_length=128)


class LoginRequest(BaseModel):
    # The 6-character rule applies when signing up, not when logging in.
    username: str = Field(min_length=1, max_length=20)
    password: str = Field(min_length=1, max_length=128)


def ensure_users_table(db: Database) -> None:
    """Create the users table, or add the is_admin column to a database made before it existed."""
    db.executescript(
        """
        CREATE TABLE IF NOT EXISTS users (
            id            INTEGER PRIMARY KEY AUTOINCREMENT,
            username      TEXT NOT NULL UNIQUE COLLATE NOCASE,
            password_hash TEXT NOT NULL,
            is_admin      INTEGER NOT NULL DEFAULT 0,
            created_at    TEXT NOT NULL
        );
        """
    )
    with db.connect() as conn:
        columns = {row["name"] for row in conn.execute("PRAGMA table_info(users)")}
        if "is_admin" not in columns:
            conn.execute("ALTER TABLE users ADD COLUMN is_admin INTEGER NOT NULL DEFAULT 0")


def set_admin(db: Database, username: str, is_admin: bool) -> bool:
    """Grant or remove admin access. Returns False if the user does not exist."""
    with db.connect() as conn:
        cur = conn.execute("UPDATE users SET is_admin = ? WHERE username = ?", (int(is_admin), username))
        return cur.rowcount == 1


def list_admins(db: Database) -> list[str]:
    with db.connect() as conn:
        return [r["username"] for r in conn.execute("SELECT username FROM users WHERE is_admin = 1 ORDER BY username")]


class AuthService(Service):
    name = "auth"

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._new_test_admin: dict | None = None

    @staticmethod
    def _user(row: sqlite3.Row) -> CurrentUser:
        # The admin flag is read from the user record here and carried inside the signed token,
        # so other components can check it without calling this service.
        return CurrentUser(id=row["id"], username=row["username"], is_admin=bool(row["is_admin"]))

    @staticmethod
    def _public(user: CurrentUser) -> dict:
        return {"id": user.id, "username": user.username, "is_admin": user.is_admin}

    def init_schema(self) -> None:
        ensure_users_table(self.db)
        self._create_test_admin()

    def _create_test_admin(self) -> None:
        with self.db.connect() as conn:
            if conn.execute("SELECT 1 FROM users WHERE username = ?", (TEST_ADMIN_USERNAME,)).fetchone():
                return
            created_at = utc_now()
            cur = conn.execute(
                "INSERT INTO users (username, password_hash, is_admin, created_at) VALUES (?, ?, 1, ?)",
                (TEST_ADMIN_USERNAME, hash_password(TEST_ADMIN_PASSWORD), created_at),
            )
            self._new_test_admin = {"user_id": cur.lastrowid, "username": TEST_ADMIN_USERNAME, "created_at": created_at}

    async def on_startup(self) -> None:
        # Announce the new account like any other sign-up, so the Profile Service creates its profile.
        if self._new_test_admin:
            await self.emit(EventType.USER_REGISTERED, self._new_test_admin)
            self._new_test_admin = None

    def _session(self, user: CurrentUser) -> dict:
        return {"token": self.auth.signer.issue(user), "user": self._public(user)}

    def routes(self) -> APIRouter:
        api = APIRouter(prefix="/api/auth", tags=["auth"])

        @api.post("/register", status_code=status.HTTP_201_CREATED)
        async def register(creds: Credentials):
            if not USERNAME_PATTERN.match(creds.username):
                raise HTTPException(422, "Username may only contain letters, numbers and underscores")
            created_at = utc_now()
            try:
                with self.db.connect() as conn:
                    cur = conn.execute(
                        "INSERT INTO users (username, password_hash, created_at) VALUES (?, ?, ?)",
                        (creds.username, hash_password(creds.password), created_at),
                    )
                    row = conn.execute("SELECT id, username, is_admin FROM users WHERE id = ?", (cur.lastrowid,)).fetchone()
            except sqlite3.IntegrityError:
                raise HTTPException(status.HTTP_409_CONFLICT, "Username is already taken")

            await self.emit(
                EventType.USER_REGISTERED,
                {"user_id": row["id"], "username": row["username"], "created_at": created_at},
            )
            return self._session(self._user(row))

        @api.post("/login")
        async def login(creds: LoginRequest):
            with self.db.connect() as conn:
                row = conn.execute(
                    "SELECT id, username, is_admin, password_hash FROM users WHERE username = ?", (creds.username,)
                ).fetchone()
            if row is None or not verify_password(creds.password, row["password_hash"]):
                raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid username or password")
            return self._session(self._user(row))

        @api.get("/me")
        async def me(user: CurrentUser = Depends(self.auth.required)):
            return self._public(user)

        return api
