"""Key/value backend: real Redis, or an in-process fallback.

The API only needs a handful of Redis primitives (counters with TTL, short strings,
lists).  ``REDIS_URL=memory://`` selects :class:`MemoryKV`, an asyncio-safe
implementation of exactly those primitives, so a fresh clone runs with zero
infrastructure.  In production point ``REDIS_URL`` at a real Redis server.
"""

from __future__ import annotations

import asyncio
import time
from collections import defaultdict
from typing import Any

from redis.asyncio import Redis


class MemoryKV:
    """Minimal in-process implementation of the Redis commands used by the app."""

    def __init__(self) -> None:
        self._data: dict[str, tuple[Any, float | None]] = {}
        self._lists: dict[str, list[str]] = defaultdict(list)
        self._lock = asyncio.Lock()

    # -- helpers ---------------------------------------------------------
    def _live(self, key: str) -> Any | None:
        item = self._data.get(key)
        if item is None:
            return None
        value, expires_at = item
        if expires_at is not None and expires_at <= time.monotonic():
            self._data.pop(key, None)
            return None
        return value

    def _store(self, key: str, value: Any, ex: int | None) -> None:
        expires_at = time.monotonic() + ex if ex else None
        self._data[key] = (value, expires_at)

    # -- commands --------------------------------------------------------
    async def get(self, key: str) -> Any | None:
        return self._live(key)

    async def set(self, key: str, value: Any, ex: int | None = None, nx: bool = False) -> bool:
        async with self._lock:
            if nx and self._live(key) is not None:
                return False
            self._store(key, value, ex)
            return True

    async def exists(self, key: str) -> int:
        return 1 if self._live(key) is not None else 0

    async def delete(self, *keys: str) -> int:
        removed = 0
        async with self._lock:
            for key in keys:
                if self._live(key) is not None:
                    removed += 1
                self._data.pop(key, None)
        return removed

    async def incr(self, key: str) -> int:
        async with self._lock:
            current = self._live(key)
            nxt = int(current or 0) + 1
            expires_at = self._data.get(key, (None, None))[1]
            self._data[key] = (nxt, expires_at)
            return nxt

    async def incrby(self, key: str, amount: int) -> int:
        async with self._lock:
            current = self._live(key)
            nxt = int(current or 0) + amount
            expires_at = self._data.get(key, (None, None))[1]
            self._data[key] = (nxt, expires_at)
            return nxt

    async def expire(self, key: str, seconds: int, nx: bool = False) -> bool:
        async with self._lock:
            item = self._data.get(key)
            if item is None:
                return False
            if nx and item[1] is not None:
                return False
            self._data[key] = (item[0], time.monotonic() + seconds)
            return True

    async def ttl(self, key: str) -> int:
        item = self._data.get(key)
        if item is None:
            return -2
        if item[1] is None:
            return -1
        return max(int(item[1] - time.monotonic()), 0)

    async def rpush(self, key: str, *values: str) -> int:
        self._lists[key].extend(values)
        return len(self._lists[key])

    async def lpop(self, key: str, count: int | None = None) -> Any:
        items = self._lists.get(key) or []
        if count is None:
            return items.pop(0) if items else None
        taken = items[:count]
        del items[:count]
        return taken

    async def llen(self, key: str) -> int:
        return len(self._lists.get(key) or [])

    async def flushdb(self) -> None:
        self._data.clear()
        self._lists.clear()

    async def ping(self) -> bool:
        return True

    async def aclose(self) -> None:
        await self.flushdb()

    # -- pipeline --------------------------------------------------------
    def pipeline(self, transaction: bool = True) -> "MemoryPipeline":
        return MemoryPipeline(self)


class MemoryPipeline:
    """Buffers commands and applies them in order, like redis-py pipelines."""

    def __init__(self, backend: MemoryKV) -> None:
        self._backend = backend
        self._commands: list[tuple[str, tuple[Any, ...], dict[str, Any]]] = []

    def __getattr__(self, name: str):
        def queue(*args: Any, **kwargs: Any) -> "MemoryPipeline":
            self._commands.append((name, args, kwargs))
            return self

        return queue

    async def execute(self) -> list[Any]:
        results: list[Any] = []
        for name, args, kwargs in self._commands:
            results.append(await getattr(self._backend, name)(*args, **kwargs))
        self._commands.clear()
        return results

    async def __aenter__(self) -> "MemoryPipeline":
        return self

    async def __aexit__(self, *exc_info: Any) -> None:
        await self.execute()


def create_kv(settings) -> Any:
    """Return a Redis client or the in-process fallback."""
    url = settings.redis_url
    if url.startswith("memory://"):
        return MemoryKV()
    return Redis.from_url(
        url,
        decode_responses=True,
        socket_connect_timeout=5,
        socket_timeout=5,
        health_check_interval=30,
    )
