from fastapi import APIRouter

from app.db import Database
from app.security import AuthGuard


class Service:
    """Base for application services. In the Client-Server design a service
    handles its HTTP routes and calls other services' methods directly when a
    request needs their work done. Services share one database, so those calls
    can join the caller's transaction (they take a `conn` argument)."""

    name = "service"

    def __init__(self, db: Database, auth: AuthGuard):
        self.db = db
        self.auth = auth

    def init_schema(self) -> None:
        pass

    def seed(self) -> None:
        """Insert starting data. Runs after every service's tables exist."""

    async def on_startup(self) -> None:
        """Runs in the background once the server is up. Must not block startup."""

    def routes(self) -> APIRouter:
        raise NotImplementedError
