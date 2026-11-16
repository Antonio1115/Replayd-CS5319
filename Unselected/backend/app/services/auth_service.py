import re
import sqlite3

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field

from app.events import EventType, utc_now
from app.security import CurrentUser, hash_password, verify_password
from app.services.base import Service

USERNAME_PATTERN = re.compile(r"^[A-Za-z0-9_]{3,20}$")


class Credentials(BaseModel):
    username: str = Field(min_length=3, max_length=20)
    password: str = Field(min_length=6, max_length=128)


class AuthService(Service):
    name = "auth"

    def init_schema(self) -> None:
        self.db.executescript(
            """
            CREATE TABLE IF NOT EXISTS users (
                id            INTEGER PRIMARY KEY AUTOINCREMENT,
                username      TEXT NOT NULL UNIQUE COLLATE NOCASE,
                password_hash TEXT NOT NULL,
                created_at    TEXT NOT NULL
            );
            """
        )

    def _session(self, user: CurrentUser) -> dict:
        return {"token": self.auth.signer.issue(user), "user": {"id": user.id, "username": user.username}}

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
                    user_id = cur.lastrowid
            except sqlite3.IntegrityError:
                raise HTTPException(status.HTTP_409_CONFLICT, "Username is already taken")

            await self.emit(
                EventType.USER_REGISTERED,
                {"user_id": user_id, "username": creds.username, "created_at": created_at},
            )
            return self._session(CurrentUser(id=user_id, username=creds.username))

        @api.post("/login")
        async def login(creds: Credentials):
            with self.db.connect() as conn:
                row = conn.execute(
                    "SELECT id, username, password_hash FROM users WHERE username = ?", (creds.username,)
                ).fetchone()
            if row is None or not verify_password(creds.password, row["password_hash"]):
                raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid username or password")
            return self._session(CurrentUser(id=row["id"], username=row["username"]))

        @api.get("/me")
        async def me(user: CurrentUser = Depends(self.auth.required)):
            return {"id": user.id, "username": user.username}

        return api
