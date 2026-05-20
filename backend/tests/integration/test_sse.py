"""
SSE endpoint tests.

The streaming endpoint (/stream/{user_id}) is not testable via standard HTTP client
because httpx.ASGITransport awaits the ASGI call to complete, but the SSE generator
is infinite. Instead we test:
  - publish endpoint (sync client, immediate response)
  - pub/sub round-trip (async unit, fakeredis)
  - 422 on invalid user_id (FastAPI validates path before auth/handler)
  - 403 when publishing to another user's channel
"""
import json
from unittest.mock import MagicMock
from uuid import UUID, uuid4

import httpx
import pytest

from app.dependencies.auth import get_current_user
from app.routers.sse import _channel
from app.services.redis.client import get_redis
from main import app


# ── Publish endpoint ─────────────────────────────────────────────

def test_publish_returns_204(client, test_user):
    response = client.post(
        "/notifications/publish",
        json={"user_id": str(test_user.id), "event": "goal_completed", "payload": {}},
    )
    assert response.status_code == 204


def test_publish_all_event_types(client, test_user):
    for event in ["goal_completed", "daily_remainder", "streak_lost", "summary_weekly"]:
        response = client.post(
            "/notifications/publish",
            json={"user_id": str(test_user.id), "event": event, "payload": {}},
        )
        assert response.status_code == 204, f"Failed for event '{event}'"


def test_publish_invalid_event_returns_422(client, test_user):
    response = client.post(
        "/notifications/publish",
        json={"user_id": str(test_user.id), "event": "nonexistent_event", "payload": {}},
    )
    assert response.status_code == 422


def test_publish_invalid_user_id_returns_422(client):
    response = client.post(
        "/notifications/publish",
        json={"user_id": "not-a-uuid", "event": "goal_completed", "payload": {}},
    )
    assert response.status_code == 422


def test_publish_without_payload_defaults_to_empty_dict(client, test_user):
    response = client.post(
        "/notifications/publish",
        json={"user_id": str(test_user.id), "event": "streak_lost"},
    )
    assert response.status_code == 204


def test_publish_other_user_id_forbidden(client, second_user):
    """Trying to publish to another user's channel must return 403."""
    response = client.post(
        "/notifications/publish",
        json={"user_id": str(second_user.id), "event": "goal_completed", "payload": {}},
    )
    assert response.status_code == 403


def test_publish_requires_auth(unauth_client, test_user):
    response = unauth_client.post(
        "/notifications/publish",
        json={"user_id": str(test_user.id), "event": "goal_completed", "payload": {}},
    )
    assert response.status_code == 401


# ── Stream endpoint — path validation only ───────────────────────
# FastAPI validates the UUID path parameter before executing any
# dependency, so an invalid UUID returns 422 immediately.

async def test_stream_invalid_user_id_returns_422():
    fake_user = MagicMock()
    fake_user.id = uuid4()
    app.dependency_overrides[get_redis] = lambda: None
    app.dependency_overrides[get_current_user] = lambda: fake_user
    try:
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://test"
        ) as ac:
            response = await ac.get("/notifications/stream/not-a-uuid")
        assert response.status_code == 422
    finally:
        app.dependency_overrides.pop(get_redis, None)
        app.dependency_overrides.pop(get_current_user, None)


# ── Pub/sub round-trip (unit level, no HTTP) ─────────────────────

async def test_publish_reaches_subscriber(fake_redis):
    user_id = str(uuid4())
    pubsub = fake_redis.pubsub()
    await pubsub.subscribe(_channel(user_id))

    message = json.dumps({"event": "goal_completed", "payload": {"x": 1}})
    await fake_redis.publish(_channel(user_id), message)

    async for raw in pubsub.listen():
        if raw["type"] == "message":
            assert json.loads(raw["data"]) == {"event": "goal_completed", "payload": {"x": 1}}
            break

    await pubsub.aclose()


async def test_channel_is_user_scoped(fake_redis):
    """Messages published to user A must not appear on user B's channel."""
    user_a, user_b = str(uuid4()), str(uuid4())
    pubsub_b = fake_redis.pubsub()
    await pubsub_b.subscribe(_channel(user_b))

    await fake_redis.publish(_channel(user_a), json.dumps({"event": "streak_lost", "payload": {}}))

    msg = await pubsub_b.get_message(ignore_subscribe_messages=True, timeout=0.1)
    assert msg is None

    await pubsub_b.aclose()


async def test_message_format_contains_event_and_payload(fake_redis):
    """POST /notifications/publish formats the Redis message correctly."""
    user_id = str(uuid4())
    fake_user = MagicMock()
    fake_user.id = UUID(user_id)

    pubsub = fake_redis.pubsub()
    await pubsub.subscribe(_channel(user_id))

    app.dependency_overrides[get_redis] = lambda: fake_redis
    app.dependency_overrides[get_current_user] = lambda: fake_user
    try:
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://test"
        ) as ac:
            await ac.post(
                "/notifications/publish",
                json={"user_id": user_id, "event": "streak_lost", "payload": {"days": 7}},
            )
    finally:
        app.dependency_overrides.pop(get_redis, None)
        app.dependency_overrides.pop(get_current_user, None)

    async for raw in pubsub.listen():
        if raw["type"] == "message":
            data = json.loads(raw["data"])
            assert data["event"] == "streak_lost"
            assert data["payload"] == {"days": 7}
            break

    await pubsub.aclose()
