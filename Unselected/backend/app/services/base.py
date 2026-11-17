from typing import Any

from fastapi import APIRouter

from app.db import Database
from app.events import Event, EventRouter
from app.events.router import Handler
from app.security import AuthGuard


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
