import uuid
from contextlib import asynccontextmanager
from typing import AsyncGenerator

import redis.asyncio as aioredis

from app.core.exceptions.redis_exceptions import LockNotAcquiredError

# Atomically delete key only if its value matches the token (prevents TOCTOU).
_RELEASE_SCRIPT = """
if redis.call("get", KEYS[1]) == ARGV[1] then
    return redis.call("del", KEYS[1])
else
    return 0
end
"""


class LockService:
    def __init__(self, redis: aioredis.Redis) -> None:
        self._r = redis

    @asynccontextmanager
    async def acquire(self, resource: str, ttl: int = 10) -> AsyncGenerator[None, None]:
        key = f"lock:{resource}"
        token = str(uuid.uuid4())
        acquired = await self._r.set(key, token, nx=True, ex=ttl)
        if not acquired:
            raise LockNotAcquiredError(f"Could not acquire lock on '{resource}'")
        try:
            yield
        finally:
            await self._r.eval(_RELEASE_SCRIPT, 1, key, token)
