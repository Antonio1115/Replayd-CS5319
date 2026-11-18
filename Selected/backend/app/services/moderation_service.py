from collections import Counter
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field, model_validator

from app.db import utc_now
from app.security import CurrentUser
from app.services.auth_service import AuthService
from app.services.base import Service
from app.services.catalog_service import CatalogService
from app.services.profile_service import ProfileService
from app.services.review_service import ReviewService, with_avatars

REASONS = ("spam", "harassment", "hate", "sexual", "violence", "impersonation", "other")
Reason = Literal["spam", "harassment", "hate", "sexual", "violence", "impersonation", "other"]
REPORTS_PER_HOUR = 20


class ReportIn(BaseModel):
    target_type: Literal["review", "user"]
    review_id: int | None = None
    username: str | None = Field(default=None, max_length=64)
    reason: Reason
    note: str = Field(default="", max_length=500)

    @model_validator(mode="after")
    def _has_target(self):
        if (self.target_type == "review") != (self.review_id is not None) or (
            self.target_type == "user" and not self.username
        ):
            raise ValueError("Give review_id for a review report, or username for a user report")
        return self


class ActionIn(BaseModel):
    reason: str = Field(default="", max_length=300)


class DismissIn(BaseModel):
    target_type: Literal["review", "user"]
    target_id: int


class ModerationService(Service):
    """Reports from users, and the tools admins use to act on them.

    Owns the `reports` and `moderation_actions` tables. Acting on content calls the owning services
    directly, inside one transaction: ReviewService hides a review, AuthService suspends an account,
    ProfileService resets a profile, and CatalogService rebuilds the affected album averages, so a
    hidden review or a suspended account stops counting toward ratings at the same moment.
    """

    name = "moderation"

    def __init__(
        self, *args, reviews: ReviewService, accounts: AuthService, profiles: ProfileService,
        catalog: CatalogService, **kwargs,
    ):
        super().__init__(*args, **kwargs)
        self.reviews = reviews
        self.accounts = accounts
        self.profiles = profiles
        self.catalog = catalog
        self.report_limit = self.auth.limited(REPORTS_PER_HOUR, 3600, "You've sent a lot of reports. Try again later.")

    def init_schema(self) -> None:
        self.db.executescript(
            """
            CREATE TABLE IF NOT EXISTS reports (
                id          {id},
                reporter_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                target_type TEXT NOT NULL CHECK (target_type IN ('review', 'user')),
                target_id   INTEGER NOT NULL,
                reason      TEXT NOT NULL,
                note        TEXT NOT NULL DEFAULT '',
                status      TEXT NOT NULL DEFAULT 'open' CHECK (status IN ('open', 'resolved', 'dismissed')),
                created_at  TEXT NOT NULL,
                resolved_at TEXT,
                resolved_by INTEGER REFERENCES users(id) ON DELETE SET NULL
            );
            -- One open report per person per target: reporting twice doesn't pile up.
            CREATE UNIQUE INDEX IF NOT EXISTS idx_reports_open
                ON reports (reporter_id, target_type, target_id) WHERE status = 'open';
            CREATE INDEX IF NOT EXISTS idx_reports_status ON reports (status, target_type, target_id);
            CREATE TABLE IF NOT EXISTS moderation_actions (
                id             {id},
                admin_id       INTEGER REFERENCES users(id) ON DELETE SET NULL,
                admin_username TEXT NOT NULL,
                action         TEXT NOT NULL,
                target_type    TEXT NOT NULL,
                target_id      INTEGER NOT NULL,
                target_label   TEXT NOT NULL,
                reason         TEXT NOT NULL DEFAULT '',
                created_at     TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS idx_moderation_actions_created ON moderation_actions (created_at);
            """
        )

    # ---- helpers ------------------------------------------------------------------------

    @staticmethod
    def _log(conn, admin: CurrentUser, action: str, target_type: str, target_id: int, label: str, reason: str) -> None:
        conn.execute(
            "INSERT INTO moderation_actions (admin_id, admin_username, action, target_type, target_id, target_label, "
            "reason, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (admin.id, admin.username, action, target_type, target_id, label, reason, utc_now()),
        )

    @staticmethod
    def _close_reports(conn, admin: CurrentUser, target_type: str, target_id: int, outcome: str) -> int:
        return conn.execute(
            "UPDATE reports SET status = ?, resolved_at = ?, resolved_by = ? "
            "WHERE target_type = ? AND target_id = ? AND status = 'open'",
            (outcome, utc_now(), admin.id, target_type, target_id),
        ).rowcount

    def _review(self, conn, review_id: int):
        row = self.reviews.get(conn, review_id)
        if row is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Review not found")
        return row

    @staticmethod
    def _user(conn, username: str):
        row = conn.execute(
            "SELECT id, username, is_admin, suspended_at, suspended_reason FROM users WHERE lower(username) = lower(?)",
            (username,),
        ).fetchone()
        if row is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "User not found")
        return row

    def _recompute_user_items(self, conn, user_id: int) -> None:
        for r in conn.execute("SELECT DISTINCT item_id FROM reviews WHERE user_id = ?", (user_id,)).fetchall():
            self.catalog.recompute_rating(conn, r["item_id"])

    def _user_previews(self, conn, user_ids: list[int]) -> dict[int, dict]:
        if not user_ids:
            return {}
        rows = conn.execute(
            "SELECT u.id, u.username, u.is_admin, u.suspended_at, u.suspended_reason, p.display_name, p.bio "
            f"FROM users u JOIN profiles p ON p.user_id = u.id WHERE u.id IN ({','.join('?' * len(user_ids))})",
            user_ids,
        ).fetchall()
        urls = self.profiles.avatar_urls(conn, [r["id"] for r in rows])
        return {
            r["id"]: {
                "id": r["id"], "username": r["username"], "display_name": r["display_name"], "bio": r["bio"],
                "is_admin": bool(r["is_admin"]), "suspended": r["suspended_at"] is not None,
                "suspended_at": r["suspended_at"], "suspended_reason": r["suspended_reason"],
                "avatar_url": urls.get(r["id"]),
            }
            for r in rows
        }

    def _review_previews(self, conn, review_ids: list[int]) -> dict[int, dict]:
        if not review_ids:
            return {}
        rows = conn.execute(
            "SELECT r.id, r.user_id, u.username, r.item_id, c.item_type, c.title, c.artist, c.artwork_url, "
            "r.rating, r.body, r.created_at, CASE WHEN r.hidden_at IS NULL THEN 0 ELSE 1 END AS hidden, "
            "r.hidden_at, r.hidden_reason FROM reviews r JOIN users u ON u.id = r.user_id "
            "JOIN catalog_items c ON c.item_id = r.item_id "
            f"WHERE r.id IN ({','.join('?' * len(review_ids))})",
            review_ids,
        ).fetchall()
        return {r["id"]: r for r in with_avatars(self.profiles, conn, rows)}

    # ---- actions ------------------------------------------------------------------------

    def report(self, reporter: CurrentUser, report: ReportIn) -> dict:
        with self.db.connect() as conn:
            if report.target_type == "review":
                row = self._review(conn, report.review_id)
                target_id, owner_id = row["id"], row["user_id"]
            else:
                row = self._user(conn, report.username)
                target_id = owner_id = row["id"]
            if owner_id == reporter.id:
                raise HTTPException(status.HTTP_400_BAD_REQUEST, "You can't report yourself")
            conn.execute(
                "INSERT INTO reports (reporter_id, target_type, target_id, reason, note, created_at) "
                "VALUES (?, ?, ?, ?, ?, ?) ON CONFLICT DO NOTHING",
                (reporter.id, report.target_type, target_id, report.reason, report.note.strip(), utc_now()),
            )
        return {"reported": True}

    def open_reports(self) -> list[dict]:
        """Open reports grouped by what they're about, most-reported first, with a preview of it."""
        with self.db.read() as conn:
            rows = conn.execute(
                "SELECT r.target_type, r.target_id, r.reason, r.note, r.created_at, u.username AS reporter "
                "FROM reports r JOIN users u ON u.id = r.reporter_id WHERE r.status = 'open' ORDER BY r.created_at"
            ).fetchall()
            groups: dict[tuple, dict] = {}
            for r in rows:
                group = groups.setdefault(
                    (r["target_type"], r["target_id"]),
                    {"target_type": r["target_type"], "target_id": r["target_id"], "reasons": Counter(),
                     "reports": [], "first_reported_at": r["created_at"]},
                )
                group["reasons"][r["reason"]] += 1
                group["reports"].append(
                    {"reporter": r["reporter"], "reason": r["reason"], "note": r["note"], "created_at": r["created_at"]}
                )
                group["last_reported_at"] = r["created_at"]
            reviews = self._review_previews(conn, [k[1] for k in groups if k[0] == "review"])
            users = self._user_previews(conn, [k[1] for k in groups if k[0] == "user"])
        result = []
        for (kind, target_id), group in groups.items():
            preview = (reviews if kind == "review" else users).get(target_id)
            if preview is None:  # deleted since it was reported
                continue
            result.append({
                **group, "reasons": dict(group["reasons"].most_common()), "report_count": len(group["reports"]),
                kind: preview,
            })
        result.sort(key=lambda g: (-g["report_count"], g["first_reported_at"]))
        return result

    def set_review_hidden(self, admin: CurrentUser, review_id: int, hide: bool, reason: str) -> dict:
        with self.db.connect() as conn:
            row = self._review(conn, review_id)
            self.reviews.set_hidden(conn, review_id, (reason or "Hidden by moderators") if hide else None)
            self.catalog.recompute_rating(conn, row["item_id"])
            if hide:
                self._close_reports(conn, admin, "review", review_id, "resolved")
            label = f"{row['username']}'s review of {row['title']}"
            self._log(conn, admin, "hide_review" if hide else "unhide_review", "review", review_id, label, reason)
            return self._review_previews(conn, [review_id])[review_id]

    def set_suspended(self, admin: CurrentUser, username: str, suspend: bool, reason: str) -> dict:
        with self.db.connect() as conn:
            row = self._user(conn, username)
            if suspend and row["id"] == admin.id:
                raise HTTPException(status.HTTP_400_BAD_REQUEST, "You can't suspend yourself")
            if suspend and row["is_admin"]:
                raise HTTPException(status.HTTP_400_BAD_REQUEST, "Remove admin access before suspending an admin")
            self.accounts.set_suspended(conn, row["id"], (reason or "Suspended by moderators") if suspend else None)
            self._recompute_user_items(conn, row["id"])  # their ratings stop (or start again) counting
            if suspend:
                self._close_reports(conn, admin, "user", row["id"], "resolved")
            self._log(conn, admin, "suspend_user" if suspend else "unsuspend_user", "user", row["id"], row["username"], reason)
            return self._user_previews(conn, [row["id"]])[row["id"]]

    def reset_profile(self, admin: CurrentUser, username: str, reason: str) -> dict:
        with self.db.connect() as conn:
            row = self._user(conn, username)
            self.profiles.reset_content(conn, row["id"])
            self._close_reports(conn, admin, "user", row["id"], "resolved")
            self._log(conn, admin, "reset_profile", "user", row["id"], row["username"], reason)
            return self._user_previews(conn, [row["id"]])[row["id"]]

    def dismiss(self, admin: CurrentUser, target_type: str, target_id: int) -> dict:
        with self.db.connect() as conn:
            closed = self._close_reports(conn, admin, target_type, target_id, "dismissed")
            if not closed:
                raise HTTPException(status.HTTP_404_NOT_FOUND, "No open reports for that")
            if target_type == "review":
                preview = self._review_previews(conn, [target_id]).get(target_id)
                label = f"{preview['username']}'s review of {preview['title']}" if preview else f"review {target_id}"
            else:
                preview = self._user_previews(conn, [target_id]).get(target_id)
                label = preview["username"] if preview else f"user {target_id}"
            self._log(conn, admin, "dismiss_reports", target_type, target_id, label, f"{closed} report(s)")
        return {"dismissed": closed}

    # ---- routes -------------------------------------------------------------------------

    def routes(self) -> APIRouter:
        api = APIRouter(tags=["moderation"])

        @api.post("/api/reports", status_code=status.HTTP_201_CREATED)
        def report(body: ReportIn, user: CurrentUser = Depends(self.report_limit)):
            """Report a review or an account. Reporting the same thing twice keeps one open report."""
            return self.report(user, body)

        @api.get("/api/reports/reasons")
        def reasons():
            return list(REASONS)

        mod = APIRouter(prefix="/api/moderation", tags=["moderation"])

        @mod.get("/reports")
        def open_reports(_: CurrentUser = Depends(self.auth.admin)):
            return self.open_reports()

        @mod.post("/reports/dismiss")
        def dismiss(body: DismissIn, admin: CurrentUser = Depends(self.auth.admin)):
            return self.dismiss(admin, body.target_type, body.target_id)

        @mod.post("/reviews/{review_id}/hide")
        def hide(review_id: int, body: ActionIn, admin: CurrentUser = Depends(self.auth.admin)):
            return self.set_review_hidden(admin, review_id, True, body.reason.strip())

        @mod.post("/reviews/{review_id}/unhide")
        def unhide(review_id: int, body: ActionIn, admin: CurrentUser = Depends(self.auth.admin)):
            return self.set_review_hidden(admin, review_id, False, body.reason.strip())

        @mod.post("/users/{username}/suspend")
        def suspend(username: str, body: ActionIn, admin: CurrentUser = Depends(self.auth.admin)):
            return self.set_suspended(admin, username, True, body.reason.strip())

        @mod.post("/users/{username}/unsuspend")
        def unsuspend(username: str, body: ActionIn, admin: CurrentUser = Depends(self.auth.admin)):
            return self.set_suspended(admin, username, False, body.reason.strip())

        @mod.post("/users/{username}/reset-profile")
        def reset(username: str, body: ActionIn, admin: CurrentUser = Depends(self.auth.admin)):
            return self.reset_profile(admin, username, body.reason.strip())

        @mod.get("/hidden")
        def hidden(_: CurrentUser = Depends(self.auth.admin)):
            """Everything currently hidden or suspended, so it can be undone."""
            with self.db.read() as conn:
                review_ids = [r["id"] for r in conn.execute(
                    "SELECT id FROM reviews WHERE hidden_at IS NOT NULL ORDER BY hidden_at DESC LIMIT 200")]
                user_ids = [r["id"] for r in conn.execute(
                    "SELECT id FROM users WHERE suspended_at IS NOT NULL ORDER BY suspended_at DESC LIMIT 200")]
                reviews, users = self._review_previews(conn, review_ids), self._user_previews(conn, user_ids)
            return {"reviews": [reviews[i] for i in review_ids], "users": [users[i] for i in user_ids]}

        @mod.get("/log")
        def log(limit: int = Query(100, ge=1, le=500), _: CurrentUser = Depends(self.auth.admin)):
            with self.db.read() as conn:
                return [dict(r) for r in conn.execute(
                    "SELECT id, admin_username, action, target_type, target_id, target_label, reason, created_at "
                    "FROM moderation_actions ORDER BY created_at DESC, id DESC LIMIT ?", (limit,))]

        api.include_router(mod)
        return api
