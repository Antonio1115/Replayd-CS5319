import base64
import json
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from pydantic import BaseModel, Field

from app.security import SESSION_COOKIE, CurrentUser, verify_password
from app.services.base import Service
from app.services.catalog_service import CatalogService


class DeleteRequest(BaseModel):
    password: str = Field(min_length=1, max_length=128)


class AccountService(Service):
    """Your data: download a copy of it, or delete your account and everything tied to it.

    Reads across the shared database to assemble the export. Deleting calls the Catalog service directly
    to take the user's ratings back out of album averages, then deletes the user row; every table that
    references a user does ON DELETE CASCADE, so the database removes the rest in the same transaction.
    """

    name = "account"

    def __init__(self, *args, catalog: CatalogService, **kwargs):
        super().__init__(*args, **kwargs)
        self.catalog = catalog

    # ---- export ------------------------------------------------------------------------

    @staticmethod
    def _rows(conn, sql: str, params: tuple) -> list[dict]:
        return [dict(r) for r in conn.execute(sql, params).fetchall()]

    def export(self, user_id: int) -> dict:
        with self.db.read() as conn:
            account = dict(conn.execute("SELECT username, is_admin, created_at FROM users WHERE id = ?", (user_id,)).fetchone())
            profile = dict(
                conn.execute(
                    "SELECT display_name, bio, favorite_albums, private_profile, share_listening, discoverable, "
                    "last_active_at, created_at FROM profiles WHERE user_id = ?",
                    (user_id,),
                ).fetchone()
            )
            profile["favorite_albums"] = json.loads(profile["favorite_albums"])
            for key in ("private_profile", "share_listening", "discoverable"):
                profile[key] = bool(profile[key])
            avatar = conn.execute("SELECT content_type, data FROM profile_avatars WHERE user_id = ?", (user_id,)).fetchone()
            people = lambda sql: [r["username"] for r in conn.execute(sql, (user_id,))]  # noqa: E731
            lastfm = conn.execute(
                "SELECT lastfm_username, share, connected_at FROM lastfm_links WHERE user_id = ?", (user_id,)
            ).fetchone()
            return {
                "exported_at": datetime.now(timezone.utc).isoformat(),
                "about": "Everything Replayd stores about your account. Passwords and login sessions are only "
                "stored as one-way hashes, so they aren't included.",
                "account": {**account, "is_admin": bool(account["is_admin"])},
                "profile": profile,
                "profile_picture": (
                    f"data:{avatar['content_type']};base64,{base64.b64encode(bytes(avatar['data'])).decode()}"
                    if avatar else None
                ),
                "reviews": self._rows(
                    conn,
                    "SELECT r.item_id, c.item_type, c.title, c.artist, r.rating, r.body, r.created_at FROM reviews r "
                    "JOIN catalog_items c ON c.item_id = r.item_id WHERE r.user_id = ? ORDER BY r.created_at",
                    (user_id,),
                ),
                "following": people(
                    "SELECT u.username FROM follows f JOIN users u ON u.id = f.followee_id WHERE f.follower_id = ?"
                ),
                "followers": people(
                    "SELECT u.username FROM follows f JOIN users u ON u.id = f.follower_id WHERE f.followee_id = ?"
                ),
                "friends": self._rows(
                    conn,
                    "SELECT u.username, f.status, CASE WHEN f.requested_by = :me THEN 'you' ELSE 'them' END AS requested_by, "
                    "f.created_at, f.accepted_at FROM friendships f "
                    "JOIN users u ON u.id = CASE WHEN f.user_low = :me THEN f.user_high ELSE f.user_low END "
                    "WHERE :me IN (f.user_low, f.user_high) ORDER BY f.created_at",
                    {"me": user_id},
                ),
                "activity": self._rows(
                    conn,
                    "SELECT a.kind, a.item_id, c.title, c.artist, a.created_at FROM activity a "
                    "JOIN catalog_items c ON c.item_id = a.item_id WHERE a.user_id = ? ORDER BY a.created_at",
                    (user_id,),
                ),
                "lastfm": (
                    {"username": lastfm["lastfm_username"], "share": bool(lastfm["share"]),
                     "connected_at": lastfm["connected_at"]}
                    if lastfm else None
                ),
            }

    # ---- delete ------------------------------------------------------------------------

    def delete(self, user_id: int) -> None:
        with self.db.connect() as conn:
            # Same transaction: take this user's ratings out of album averages, then delete the account.
            for review in conn.execute("SELECT item_id, rating FROM reviews WHERE user_id = ?", (user_id,)).fetchall():
                self.catalog.remove_rating(conn, review["item_id"], review["rating"])
            conn.execute("DELETE FROM users WHERE id = ?", (user_id,))  # cascades to every other table

    def routes(self) -> APIRouter:
        api = APIRouter(prefix="/api/account", tags=["account"])

        @api.get("/export")
        def export(user: CurrentUser = Depends(self.auth.required)):
            data = self.export(user.id)
            filename = f"replayd-{user.username}-{datetime.now(timezone.utc):%Y-%m-%d}.json"
            return Response(
                json.dumps(data, indent=2, ensure_ascii=False),
                media_type="application/json",
                headers={"Content-Disposition": f'attachment; filename="{filename}"', "Cache-Control": "no-store"},
            )

        @api.delete("", status_code=status.HTTP_204_NO_CONTENT)
        def delete_account(
            confirm: DeleteRequest, request: Request, response: Response, user: CurrentUser = Depends(self.auth.required)
        ):
            """Permanently delete your account. Asks for your password again so a borrowed session can't."""
            with self.db.read() as conn:
                row = conn.execute("SELECT password_hash FROM users WHERE id = ?", (user.id,)).fetchone()
            if row is None or not verify_password(confirm.password, row["password_hash"]):
                raise HTTPException(status.HTTP_403_FORBIDDEN, "Password is incorrect")
            self.delete(user.id)
            response.delete_cookie(SESSION_COOKIE, path="/")

        return api
