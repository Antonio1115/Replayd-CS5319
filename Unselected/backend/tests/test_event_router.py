import asyncio

from app.db import Database
from app.events import Event, EventRouter


def test_duplicate_event_is_delivered_once(tmp_path):
    async def scenario():
        router = EventRouter(Database(tmp_path / "router.db"))
        calls = []

        async def handler(event):
            calls.append(event.event_id)

        router.subscribe("Ping", "listener", handler)
        await router.start()
        event = Event(type="Ping", source="test", payload={})
        first = await router.publish(event)
        second = await router.publish(event)
        await router.drain()
        await router.stop()
        return first, second, calls, event.event_id

    first, second, calls, event_id = asyncio.run(scenario())
    assert first is True
    assert second is False
    assert calls == [event_id]


def test_failing_subscriber_does_not_block_others(tmp_path):
    async def scenario():
        router = EventRouter(Database(tmp_path / "router.db"))
        received = []

        async def broken(_):
            raise RuntimeError("boom")

        async def healthy(event):
            received.append(event.payload["n"])

        router.subscribe("Ping", "broken", broken)
        router.subscribe("Ping", "healthy", healthy)
        await router.start()
        await router.publish(Event(type="Ping", source="test", payload={"n": 1}))
        await router.drain()
        await router.stop()
        return received, router.recent_events(1)[0]["deliveries"]

    received, deliveries = asyncio.run(scenario())
    assert received == [1]
    by_subscriber = {d["subscriber"]: d for d in deliveries}
    assert by_subscriber["broken"]["status"] == "failed"
    assert by_subscriber["broken"]["attempts"] == EventRouter.MAX_ATTEMPTS
    assert by_subscriber["healthy"]["status"] == "delivered"


def test_undelivered_events_are_replayed_after_restart(tmp_path):
    db_path = tmp_path / "router.db"

    async def first_run():
        router = EventRouter(Database(db_path))

        async def broken(_):
            raise RuntimeError("service down")

        router.subscribe("Ping", "listener", broken)
        await router.start()
        await router.publish(Event(type="Ping", source="test", payload={"n": 7}))
        await router.drain()
        await router.stop()

    async def second_run():
        router = EventRouter(Database(db_path))
        received = []

        async def recovered(event):
            received.append(event.payload["n"])

        router.subscribe("Ping", "listener", recovered)
        await router.start()
        await router.drain()
        await router.stop()
        return received

    asyncio.run(first_run())
    assert asyncio.run(second_run()) == [7]
