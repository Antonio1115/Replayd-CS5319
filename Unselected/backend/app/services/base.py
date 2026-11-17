from typing import Any

from fastapi import APIRouter

from app.db import Database
from app.events import Event, EventRouter
from app.events.router import Handler
from app.security import AuthGuard


def save_author(db: Database, table: str, event: Event) -> None:
    """Keep a service's local copy of an author's profile picture, from a ProfileUpdated event.
    The event timestamp guards against an older event (e.g. a retry) overwriting a newer one."""
    p = event.payload
    with db.connect() as conn:
        conn.execute(
            f"INSERT INTO {table} (user_id, avatar_url, updated_at) VALUES (?, ?, ?) "
            "ON CONFLICT(user_id) DO UPDATE SET avatar_url = excluded.avatar_url, updated_at = excluded.updated_at "
            f"WHERE excluded.updated_at >= {table}.updated_at",
            (p["user_id"], p["avatar_url"], event.timestamp),
        )


class Service:
    """Base for application services. A service owns its own tables and talks
    to other services only by emitting and subscribing to events."""

    name = "service"

    def __init__(self, db: Database, router: EventRouter, auth: AuthGuard):
        self.db = db
        self.router = router
        self.auth = auth

    def init_schema(self) -> None:
        pass

    def register_subscriptions(self) -> None:
        pass

    async def on_startup(self) -> None:
        """Runs in the background once the event router is up. Must not block startup."""

    def routes(self) -> APIRouter:
        raise NotImplementedError

    def subscribe(self, event_type: str, handler: Handler) -> None:
        self.router.subscribe(event_type, self.name, handler)

    async def emit(self, event_type: str, payload: dict[str, Any]) -> None:
        await self.router.publish(Event(type=event_type, source=self.name, payload=payload))
