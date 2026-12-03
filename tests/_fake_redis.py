"""An in-memory stand-in for one Redis, as several workers share it.

A ``FakeHub`` routes a ``publish`` to every subscribed ``FakePubSub`` —
exactly what Redis does, delivery to the publisher's own connection
included — and ``drop()`` breaks every open Pub/Sub connection, as a
Redis restart does. ``FakeRedis`` is the client surface ``RedisBroker``
touches.
"""

from __future__ import annotations

import asyncio


class FakePubSub:
    """Mimics the subset of ``redis.asyncio.client.PubSub`` we exercise."""

    def __init__(self, hub: FakeHub) -> None:
        self._hub = hub
        self._queue: asyncio.Queue[dict] = asyncio.Queue()
        self._channels: set[str] = set()

    async def subscribe(self, channel: str) -> None:
        self._channels.add(channel)
        self._hub._subscribers.append(self)

    async def listen(self):
        while True:
            item = await self._queue.get()
            if isinstance(item, Exception):
                raise item
            yield item

    async def aclose(self) -> None:
        if self in self._hub._subscribers:
            self._hub._subscribers.remove(self)

    def _deliver(self, channel: str, data: str) -> None:
        if channel in self._channels:
            self._queue.put_nowait(
                {"type": "message", "channel": channel, "data": data}
            )


class FakeRedis:
    """Mimics the ``publish`` / ``pubsub`` / ``aclose`` surface RedisBroker
    touches. Multiple clients share one :class:`FakeHub` to simulate a
    single Redis instance seen by several workers."""

    def __init__(self, hub: FakeHub) -> None:
        self._hub = hub

    async def publish(self, channel: str, data: str) -> None:
        self._hub.publish(channel, data)

    def pubsub(self) -> FakePubSub:
        return FakePubSub(self._hub)

    async def aclose(self) -> None:
        pass


class FakeHub:
    """The shared Pub/Sub bus every fake client of one 'Redis' publishes to."""

    def __init__(self) -> None:
        self._subscribers: list[FakePubSub] = []

    def publish(self, channel: str, data: str) -> None:
        for sub in list(self._subscribers):
            sub._deliver(channel, data)

    def drop(self) -> None:
        """Every open Pub/Sub connection breaks, as when Redis restarts:
        each listener raises, and the hub forgets the subscriptions."""
        for sub in self._subscribers:
            sub._queue.put_nowait(ConnectionError("Connection closed by server."))
        self._subscribers.clear()
