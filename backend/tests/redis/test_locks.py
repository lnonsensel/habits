"""
LockService tests.

fakeredis does not support Lua `eval`. We patch redis.eval with a Python
function that replicates the compare-and-delete script behaviour exactly.
This keeps tests fast and deterministic without requiring a real Redis instance.
"""
import pytest
from unittest.mock import AsyncMock, patch

from app.core.exceptions.redis_exceptions import LockNotAcquiredError
from app.services.redis.locks import LockService


async def _lua_release(script: str, numkeys: int, key: str, token: str, *, redis) -> int:
    """Python equivalent of the Lua compare-and-delete script."""
    current = await redis.get(key)
    if current == token:
        return await redis.delete(key)
    return 0


@pytest.fixture
def locks(fake_redis):
    svc = LockService(fake_redis)
    # Patch eval so it calls our Python emulation instead of Lua
    async def patched_eval(script, numkeys, *args):
        return await _lua_release(script, numkeys, args[0], args[1], redis=fake_redis)
    fake_redis.eval = patched_eval
    return svc


async def test_lock_acquired_and_released(locks, fake_redis):
    async with locks.acquire("resource:1"):
        assert await fake_redis.exists("lock:resource:1")
    assert not await fake_redis.exists("lock:resource:1")


async def test_double_lock_raises(locks):
    async with locks.acquire("resource:2"):
        with pytest.raises(LockNotAcquiredError):
            async with locks.acquire("resource:2"):
                pass


async def test_lock_released_after_exception(locks, fake_redis):
    with pytest.raises(ValueError):
        async with locks.acquire("resource:3"):
            raise ValueError("something went wrong")
    assert not await fake_redis.exists("lock:resource:3")


async def test_lock_not_released_if_stolen(locks, fake_redis):
    """If another holder overwrites the key, we must not delete their lock."""
    async with locks.acquire("resource:4"):
        await fake_redis.set("lock:resource:4", "stolen-token")
    # The stolen lock must still exist — our token no longer matches
    assert await fake_redis.exists("lock:resource:4")


async def test_different_resources_are_independent(locks):
    async with locks.acquire("resource:A"):
        async with locks.acquire("resource:B"):
            pass  # both should succeed without conflict
