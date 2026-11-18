"""Server Monitor: the Client-Server counterpart of the Event-Driven build's Events page.

In this design every piece of work happens inside an HTTP request, so the useful thing to watch is the
requests themselves: which service handled each one, its status, and how long the server took. A small
middleware times every /api request and keeps the most recent ones in memory. Only admins can read them.
"""

import time
from collections import deque
from datetime import datetime, timezone
from statistics import mean

from fastapi import APIRouter, Depends, FastAPI, Query, Request

from app.security import AuthGuard

SERVICE_BY_PREFIX = {
    "auth": "auth",
    "profiles": "profile",
    "reviews": "review",
    "catalog": "catalog",
    "feed": "feed",
    "friends": "friends",
    "activity": "activity",
    "lastfm": "lastfm",
    "account": "account",
    "reports": "moderation",
    "moderation": "moderation",
}


def _service_for(path: str) -> str:
    parts = path.split("/")
    return SERVICE_BY_PREFIX.get(parts[2] if len(parts) > 2 else "", "server")


class RequestLog:
    def __init__(self, history: int = 500):
        self.started_at = datetime.now(timezone.utc).isoformat()
        self.total = 0
        self._recent: deque[dict] = deque(maxlen=history)

    def record(self, entry: dict) -> None:
        self.total += 1
        self._recent.append(entry)

    def recent(self, limit: int) -> list[dict]:
        return list(self._recent)[-limit:][::-1]

    def stats(self) -> list[dict]:
        """Per-endpoint counts and timings over the requests still in memory."""
        groups: dict[tuple[str, str], list[dict]] = {}
        for entry in self._recent:
            groups.setdefault((entry["method"], entry["route"]), []).append(entry)
        rows = []
        for (method, route), entries in groups.items():
            durations = sorted(e["duration_ms"] for e in entries)
            rows.append(
                {
                    "method": method,
                    "route": route,
                    "service": entries[0]["service"],
                    "requests": len(entries),
                    "avg_ms": round(mean(durations), 1),
                    "p95_ms": durations[min(len(durations) - 1, int(len(durations) * 0.95))],
                    "max_ms": durations[-1],
                    "errors": sum(1 for e in entries if e["status"] >= 400),
                }
            )
        return sorted(rows, key=lambda r: r["requests"], reverse=True)


def install_monitor(app: FastAPI, auth: AuthGuard, history: int = 500) -> RequestLog:
    log = RequestLog(history)

    @app.middleware("http")
    async def time_requests(request: Request, call_next):
        path = request.url.path
        if not path.startswith("/api/") or path.startswith("/api/monitor"):
            return await call_next(request)
        started = time.perf_counter()
        response = await call_next(request)
        duration_ms = round((time.perf_counter() - started) * 1000, 1)
        route = request.scope.get("route")
        user = auth.user_from_request(request)
        log.record(
            {
                "at": datetime.now(timezone.utc).isoformat(),
                "method": request.method,
                # The route template ("/api/profiles/{username}") groups requests for the stats table.
                "route": getattr(route, "path", path),
                "path": path,
                "service": _service_for(path),
                "status": response.status_code,
                "duration_ms": duration_ms,
                "user": user.username if user else None,
            }
        )
        return response

    api = APIRouter(prefix="/api/monitor", tags=["server monitor"], dependencies=[Depends(auth.admin)])

    @api.get("/requests")
    def recent_requests(limit: int = Query(50, ge=1, le=500)):
        return log.recent(limit)

    @api.get("/stats")
    def stats():
        return {"started_at": log.started_at, "total_requests": log.total, "endpoints": log.stats()}

    app.include_router(api)
    return log
