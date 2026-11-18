from fastapi import APIRouter, Depends, Query

from app.security import CurrentUser
from app.services.base import Service
from app.services.privacy import viewer_params, visible_author_sql
from app.services.profile_service import ProfileService
from app.services.review_service import REVIEW_SELECT, with_avatars


class FeedService(Service):
    """Builds a user's home feed when it is requested, by querying the shared
    follows and reviews tables. There is no stored copy to keep in sync, so a
    new review or follow shows up on the very next request."""

    name = "feed"

    def __init__(self, *args, profiles: ProfileService, **kwargs):
        super().__init__(*args, **kwargs)
        self.profiles = profiles  # for authors' profile pictures

    def routes(self) -> APIRouter:
        api = APIRouter(prefix="/api/feed", tags=["feed"])

        @api.get("")
        def my_feed(limit: int = Query(50, ge=1, le=100), user: CurrentUser = Depends(self.auth.required)):
            with self.db.read() as conn:
                rows = conn.execute(
                    f"{REVIEW_SELECT} JOIN follows f ON f.followee_id = r.user_id "
                    # Following a private profile doesn't reveal its reviews; becoming friends does.
                    f"WHERE f.follower_id = ? AND {visible_author_sql('r.user_id')} ORDER BY r.created_at DESC LIMIT ?",
                    (user.id, *viewer_params(user), limit),
                ).fetchall()
                return with_avatars(self.profiles, conn, rows)

        return api
