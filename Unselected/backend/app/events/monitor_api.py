from fastapi import APIRouter, Depends, Query

from app.events.router import EventRouter
from app.security import AuthGuard


def build_monitor_routes(router: EventRouter, auth: AuthGuard) -> APIRouter:
    """Read-only view of the Event Router. Event payloads include user activity
    (follows, review text), so only the admin account can see it."""
    api = APIRouter(prefix="/api/events", tags=["event monitor"], dependencies=[Depends(auth.admin)])

    @api.get("")
    async def recent_events(limit: int = Query(50, ge=1, le=200)):
        return router.recent_events(limit)

    @api.get("/subscriptions")
    async def subscriptions():
        return router.subscriptions()

    @api.get("/stats")
    async def stats():
        return router.delivery_stats()

    return api
