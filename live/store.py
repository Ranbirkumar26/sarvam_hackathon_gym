"""Short-lived shared notes: limits, replies waiting to be spoken, the coach's sounds.

Kept in Redis when REDIS_URL is set, so they survive a redeploy and several copies of the app can share them.
Without Redis, or while it is down, they are kept in this process. The app never stops working because of it.
"""
from __future__ import annotations

import os
import time
from collections import OrderedDict

from .health import log

try:
    import redis.asyncio as redis
except ImportError:         # optional: only needed with REDIS_URL
    redis = None

MOST = 5000                 # things kept in this process
REST = 30                   # seconds to leave a broken Redis alone


class Store:
    def __init__(self, url: str | None = None, clock=time.monotonic) -> None:
        url = os.environ.get("REDIS_URL", "") if url is None else url
        self.far = redis.from_url(url, socket_timeout=2, socket_connect_timeout=2) if url.startswith(("redis://", "rediss://")) and redis else None
        self.clock, self.down_until = clock, 0.0
        self.near: OrderedDict[str, tuple[float, bytes | int]] = OrderedDict()      # key: (when it ends, what)

    @property
    def shared(self) -> bool:
        return self.far is not None and self.clock() >= self.down_until

    async def _ask(self, command: str, *args, **kw):
        """(True, answer), or (False, None) when Redis isn't there and this process has to do."""
        if not self.shared:
            return False, None
        try:
            return True, await getattr(self.far, command)(*args, **kw)
        except (redis.RedisError, OSError, RuntimeError) as e:
            self.down_until = self.clock() + REST
            log("redis_down", error=type(e).__name__)
            return False, None

    def _mine(self, key: str):
        ends, what = self.near.get(key, (0, None))
        if ends > self.clock():
            return what
        self.near.pop(key, None)
        return None

    def _keep(self, key: str, what: bytes | int, ends: float) -> None:
        self.near[key] = (ends, what)
        self.near.move_to_end(key)
        while len(self.near) > MOST:
            self.near.popitem(last=False)

    async def get(self, key: str) -> bytes | None:
        there, what = await self._ask("get", key)
        return what if there and what is not None else self._mine(key)

    async def put(self, key: str, what: bytes, seconds: int) -> None:
        there, _ = await self._ask("set", key, what, ex=seconds)
        if not there:
            self._keep(key, what, self.clock() + seconds)

    async def take(self, key: str) -> bytes | None:
        """Reads something once. After that it is gone."""
        there, what = await self._ask("getdel", key)
        if there and what is not None:
            return what
        mine = self._mine(key)
        self.near.pop(key, None)
        return mine

    async def count(self, key: str, seconds: int) -> int:
        """Adds one, and says how many there have been. The count starts again after `seconds`."""
        there, n = await self._ask("incr", key)
        if there:
            if n == 1:
                await self._ask("expire", key, seconds)
            return int(n)
        old = self._mine(key)
        ends = self.near[key][0] if old is not None else self.clock() + seconds
        self._keep(key, (old or 0) + 1, ends)
        return (old or 0) + 1
