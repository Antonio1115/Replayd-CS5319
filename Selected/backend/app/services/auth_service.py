import re
import sqlite3

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field

from app.db import Database, utc_now
from app.security import CurrentUser, hash_password, verify_password
from app.services.base import Service
from app.services.profile_service import ProfileService

USERNAME_PATTERN = re.compile(r"^[A-Za-z0-9_]{3,20}$")

# Test admin account created on first startup so the Server Monitor can be tried without setup.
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
        return conn.execute("UPDATE users SET is_admin = ? WHERE username = ?", (int(is_admin), username)).rowcount == 1


def list_admins(db: Database) -> list[str]:
    with db.read() as conn:
        return [r["username"] for r in conn.execute("SELECT username FROM users WHERE is_admin = 1 ORDER BY username")]


class AuthService(Service):
    name = "auth"

    def __init__(self, *args, profiles: ProfileService, **kwargs):
        super().__init__(*args, **kwargs)
        self.profiles = profiles  # direct dependency: sign-up creates the profile

    def init_schema(self) -> None:
        ensure_users_table(self.db)
        self._create_test_admin()

    def _create_test_admin(self) -> None:
        # Runs after the Profile service's schema exists (see main.py), so the admin gets a profile
        # in the same transaction, exactly like a normal sign-up.
        with self.db.connect() as conn:
            if conn.execute("SELECT 1 FROM users WHERE username = ?", (TEST_ADMIN_USERNAME,)).fetchone():
                return
            created_at = utc_now()
            cur = conn.execute(
                "INSERT INTO users (username, password_hash, is_admin, created_at) VALUES (?, ?, 1, ?)",
                (TEST_ADMIN_USERNAME, hash_password(TEST_ADMIN_PASSWORD), created_at),
            )
            self.profiles.create_profile(conn, cur.lastrowid, TEST_ADMIN_USERNAME, created_at)

    @staticmethod
    def _user(row: sqlite3.Row) -> CurrentUser:
        # The admin flag is read from the user record at login and carried inside the signed token.
        return CurrentUser(id=row["id"], username=row["username"], is_admin=bool(row["is_admin"]))

    @staticmethod
    def _public(user: CurrentUser) -> dict:
        return {"id": user.id, "username": user.username, "is_admin": user.is_admin}

    def _session(self, user: CurrentUser) -> dict:
        return {"token": self.auth.signer.issue(user), "user": self._public(user)}

    def register(self, username: str, password: str) -> dict:
        if not USERNAME_PATTERN.match(username):
            raise HTTPException(422, "Username may only contain letters, numbers and underscores")
        created_at = utc_now()
        try:
            with self.db.connect() as conn:
                cur = conn.execute(
                    "INSERT INTO users (username, password_hash, created_at) VALUES (?, ?, ?)",
                    (username, hash_password(password), created_at),
                )
                # Same transaction: the account and its profile exist together or not at all.
                self.profiles.create_profile(conn, cur.lastrowid, username, created_at)
        except sqlite3.IntegrityError:
            raise HTTPException(status.HTTP_409_CONFLICT, "Username is already taken")
        return self._session(CurrentUser(id=cur.lastrowid, username=username))

    def routes(self) -> APIRouter:
        api = APIRouter(prefix="/api/auth", tags=["auth"])

        @api.post("/register", status_code=status.HTTP_201_CREATED)
        def register(creds: Credentials):
            return self.register(creds.username, creds.password)

        @api.post("/login")
        def login(creds: LoginRequest):
            with self.db.read() as conn:
                row = conn.execute(
                    "SELECT id, username, is_admin, password_hash FROM users WHERE username = ?", (creds.username,)
                ).fetchone()
            if row is None or not verify_password(creds.password, row["password_hash"]):
                raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid username or password")
            return self._session(self._user(row))

        @api.get("/me")
        def me(user: CurrentUser = Depends(self.auth.required)):
            return self._public(user)

        return api
