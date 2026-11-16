import asyncio
import json
import logging
import time
from collections import defaultdict
from typing import Awaitable, Callable

from app.db import Database
from app.events.event import Event, utc_now

Handler = Callable[[Event], Awaitable[None]]

log = logging.getLogger("replayd.events")

SCHEMA = """
CREATE TABLE IF NOT EXISTS event_log (
    event_id  TEXT PRIMARY KEY,
    type      TEXT NOT NULL,
    source    TEXT NOT NULL,
    timestamp TEXT NOT NULL,
    payload   TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS event_deliveries (
    event_id     TEXT NOT NULL,
    subscriber   TEXT NOT NULL,
    status       TEXT NOT NULL,
    attempts     INTEGER NOT NULL,
    error        TEXT,
    latency_ms   REAL,
    delivered_at TEXT NOT NULL,
    PRIMARY KEY (event_id, subscriber)
);
"""


class EventRouter:
    """Central event router: the only connector between application services.

    Publishers hand events to the router and return immediately; a single
    background worker dispatches each event to every subscriber of its type.
    Every event is persisted, so delivery is at-least-once across restarts,
    and per-(event, subscriber) delivery records keep it exactly-once in
    normal operation.
    """

    MAX_ATTEMPTS = 3

    def __init__(self, db: Database, delay_ms: int = 0):
        self._db = db
        self._delay = delay_ms / 1000
        self._subscriptions: dict[str, list[tuple[str, Handler]]] = defaultdict(list)
        self._queue: asyncio.Queue[tuple[Event, float]] | None = None
        self._worker: asyncio.Task | None = None
        db.executescript(SCHEMA)

    def subscribe(self, event_type: str, subscriber: str, handler: Handler) -> None:
        self._subscriptions[event_type].append((subscriber, handler))

    def subscriptions(self) -> dict[str, list[str]]:
        return {etype: [name for name, _ in subs] for etype, subs in self._subscriptions.items()}

    async def start(self) -> None:
        self._queue = asyncio.Queue()
        self._worker = asyncio.create_task(self._run(), name="event-router")
        self._requeue_undelivered()

    async def stop(self) -> None:
        if self._worker:
            self._worker.cancel()
            try:
                await self._worker
            except asyncio.CancelledError:
                pass
            self._worker = None

    async def publish(self, event: Event) -> bool:
        """Returns False when the event id was already published (duplicate suppressed)."""
        with self._db.connect() as conn:
            cur = conn.execute(
                "INSERT OR IGNORE INTO event_log (event_id, type, source, timestamp, payload) VALUES (?, ?, ?, ?, ?)",
                (event.event_id, event.type, event.source, event.timestamp, json.dumps(event.payload)),
            )
        if cur.rowcount == 0:
            log.info("Duplicate event %s (%s) ignored", event.event_id, event.type)
            return False
        self._enqueue(event)
        log.info("%s published %s %s", event.source, event.type, event.event_id)
        return True

    async def drain(self) -> None:
        if self._queue:
            await self._queue.join()

    def _enqueue(self, event: Event) -> None:
        if self._queue is None:
            raise RuntimeError("EventRouter.start() must be called before publishing")
        self._queue.put_nowait((event, time.perf_counter()))

    def _requeue_undelivered(self) -> None:
        with self._db.connect() as conn:
            rows = conn.execute("SELECT * FROM event_log ORDER BY rowid").fetchall()
            delivered = {
                (r["event_id"], r["subscriber"])
                for r in conn.execute("SELECT event_id, subscriber FROM event_deliveries WHERE status = 'delivered'")
            }
        for row in rows:
            subscribers = self._subscriptions.get(row["type"], [])
            if any((row["event_id"], name) not in delivered for name, _ in subscribers):
                self._enqueue(self._row_to_event(row))

    async def _run(self) -> None:
        assert self._queue is not None
        while True:
            event, enqueued_at = await self._queue.get()
            try:
                if self._delay:
                    await asyncio.sleep(self._delay)
                await self._dispatch(event, enqueued_at)
            except Exception:
                log.exception("Unexpected router failure while dispatching %s", event.event_id)
            finally:
                self._queue.task_done()

    async def _dispatch(self, event: Event, enqueued_at: float) -> None:
        for subscriber, handler in list(self._subscriptions.get(event.type, [])):
            if self._already_delivered(event.event_id, subscriber):
                continue
            error = None
            attempts = 0
            while attempts < self.MAX_ATTEMPTS:
                attempts += 1
                try:
                    await handler(event)
                    error = None
                    break
                except Exception as exc:
                    error = f"{type(exc).__name__}: {exc}"
                    log.warning("%s failed on %s (attempt %d): %s", subscriber, event.type, attempts, error)
                    await asyncio.sleep(0.05 * attempts)
            latency_ms = (time.perf_counter() - enqueued_at) * 1000
            self._record_delivery(event.event_id, subscriber, attempts, error, latency_ms)

    def _already_delivered(self, event_id: str, subscriber: str) -> bool:
        with self._db.connect() as conn:
            row = conn.execute(
                "SELECT 1 FROM event_deliveries WHERE event_id = ? AND subscriber = ? AND status = 'delivered'",
                (event_id, subscriber),
            ).fetchone()
        return row is not None

    def _record_delivery(self, event_id: str, subscriber: str, attempts: int, error: str | None, latency_ms: float) -> None:
        with self._db.connect() as conn:
            conn.execute(
                "INSERT OR REPLACE INTO event_deliveries "
                "(event_id, subscriber, status, attempts, error, latency_ms, delivered_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
                (event_id, subscriber, "failed" if error else "delivered", attempts, error, round(latency_ms, 3), utc_now()),
            )

    @staticmethod
    def _row_to_event(row) -> Event:
        return Event(
            type=row["type"],
            source=row["source"],
            payload=json.loads(row["payload"]),
            event_id=row["event_id"],
            timestamp=row["timestamp"],
        )

    def recent_events(self, limit: int = 50) -> list[dict]:
        with self._db.connect() as conn:
            rows = conn.execute("SELECT * FROM event_log ORDER BY rowid DESC LIMIT ?", (limit,)).fetchall()
            ids = [r["event_id"] for r in rows]
            deliveries: dict[str, list[dict]] = defaultdict(list)
            if ids:
                placeholders = ",".join("?" * len(ids))
                for d in conn.execute(
                    f"SELECT * FROM event_deliveries WHERE event_id IN ({placeholders}) ORDER BY delivered_at", ids
                ):
                    deliveries[d["event_id"]].append(
                        {
                            "subscriber": d["subscriber"],
                            "status": d["status"],
                            "attempts": d["attempts"],
                            "error": d["error"],
                            "latency_ms": d["latency_ms"],
                        }
                    )
        return [
            {**self._row_to_event(r).to_dict(), "deliveries": deliveries.get(r["event_id"], [])}
            for r in rows
        ]

    def delivery_stats(self) -> list[dict]:
        with self._db.connect() as conn:
            rows = conn.execute(
                "SELECT subscriber, COUNT(*) AS deliveries, "
                "ROUND(AVG(latency_ms), 3) AS avg_latency_ms, ROUND(MAX(latency_ms), 3) AS max_latency_ms, "
                "SUM(CASE WHEN status = 'failed' THEN 1 ELSE 0 END) AS failed "
                "FROM event_deliveries GROUP BY subscriber ORDER BY subscriber"
            ).fetchall()
        return [dict(r) for r in rows]
