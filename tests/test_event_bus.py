import asyncio
import threading
from dataclasses import dataclass

from jarvis.core.event_bus import Event, EventBus


@dataclass(frozen=True, kw_only=True)
class Ping(Event):
    n: int


@dataclass(frozen=True, kw_only=True)
class SpecialPing(Ping):
    pass


async def test_sync_and_async_handlers_receive_events():
    bus, got = EventBus(), []

    async def async_handler(e: Ping) -> None:
        await asyncio.sleep(0)
        got.append(("async", e.n))

    bus.subscribe(Ping, lambda e: got.append(("sync", e.n)))
    bus.subscribe(Ping, async_handler)
    await bus.publish(Ping(n=1))
    assert got == [("sync", 1), ("async", 1)]


async def test_base_class_subscription_gets_subclasses():
    bus, got = EventBus(), []
    bus.subscribe(Event, lambda e: got.append(type(e).__name__))
    await bus.publish(SpecialPing(n=2))
    assert got == ["SpecialPing"]


async def test_failing_handler_does_not_block_others(caplog):
    bus, got = EventBus(), []

    def boom(_e: Ping) -> None:
        raise RuntimeError("boom")

    bus.subscribe(Ping, boom)
    bus.subscribe(Ping, lambda e: got.append(e.n))
    await bus.publish(Ping(n=3))
    assert got == [3]
    assert "boom" in caplog.text


async def test_unsubscribe():
    bus, got = EventBus(), []
    unsub = bus.subscribe(Ping, lambda e: got.append(e.n))
    unsub()
    unsub()  # second call is harmless
    await bus.publish(Ping(n=4))
    assert got == []


async def test_publish_threadsafe_from_worker_thread():
    bus = EventBus()
    received = asyncio.Event()
    bus.subscribe(Ping, lambda e: received.set())
    loop = asyncio.get_running_loop()
    t = threading.Thread(target=bus.publish_threadsafe, args=(Ping(n=5), loop))
    t.start()
    t.join()
    await asyncio.wait_for(received.wait(), 2)


async def test_publish_nowait():
    bus = EventBus()
    received = asyncio.Event()
    bus.subscribe(Ping, lambda e: received.set())
    bus.publish_nowait(Ping(n=6))
    await asyncio.wait_for(received.wait(), 2)
