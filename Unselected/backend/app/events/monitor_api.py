from fastapi import APIRouter, Query

from app.events.router import EventRouter


def build_monitor_routes(router: EventRouter) -> APIRouter:
    api = APIRouter(prefix="/api/events", tags=["event monitor"])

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
