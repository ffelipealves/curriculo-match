from __future__ import annotations

import asyncio
import threading


class EventHub:
    """
    Pub/sub leve e thread-safe para empurrar atualizações das threads do JobQueue
    diretamente para conexões Server-Sent Events (SSE) no loop asyncio do FastAPI.
    """

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._version = 0
        self._subscribers: set[tuple[asyncio.AbstractEventLoop, asyncio.Queue[int]]] = set()

    @property
    def version(self) -> int:
        with self._lock:
            return self._version

    def subscribe(
        self, loop: asyncio.AbstractEventLoop
    ) -> tuple[asyncio.AbstractEventLoop, asyncio.Queue[int]]:
        queue: asyncio.Queue[int] = asyncio.Queue(maxsize=1)
        token = (loop, queue)
        with self._lock:
            self._subscribers.add(token)
        return token

    def unsubscribe(
        self, token: tuple[asyncio.AbstractEventLoop, asyncio.Queue[int]]
    ) -> None:
        with self._lock:
            self._subscribers.discard(token)

    def publish(self) -> int:
        with self._lock:
            self._version += 1
            version = self._version
            subscribers = list(self._subscribers)

        for loop, queue in subscribers:
            if loop.is_closed():
                continue
            try:
                loop.call_soon_threadsafe(_enqueue_latest, queue, version)
            except RuntimeError:
                pass
        return version


def _enqueue_latest(queue: asyncio.Queue[int], version: int) -> None:
    try:
        while not queue.empty():
            queue.get_nowait()
    except asyncio.QueueEmpty:
        pass
    try:
        queue.put_nowait(version)
    except asyncio.QueueFull:
        pass


event_hub = EventHub()
