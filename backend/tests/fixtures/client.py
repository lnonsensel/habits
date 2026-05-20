from types import SimpleNamespace

import fakeredis.aioredis
import pytest
from unittest.mock import AsyncMock, patch
from fastapi.testclient import TestClient

from app.dependencies.auth import get_current_user
from app.services.redis.client import get_redis
from main import app


def _make_proxy(user):
    """
    Return a plain object that looks like a User to the router_factory
    (needs only .id).  We intentionally avoid keeping the SQLAlchemy ORM
    object alive across requests because session.close() detaches it.
    """
    return SimpleNamespace(id=user.id)


@pytest.fixture
def client(db_session, test_user):
    """
    TestClient authenticated as test_user.
    get_current_user is overridden so no real JWT is needed.
    """
    proxy = _make_proxy(test_user)
    fake = fakeredis.aioredis.FakeRedis(decode_responses=True)
    app.dependency_overrides[get_redis] = lambda: fake
    app.dependency_overrides[get_current_user] = lambda: proxy

    with (
        patch("app.core.fastapi.init_redis", new_callable=AsyncMock),
        patch("app.core.fastapi.close_redis", new_callable=AsyncMock),
    ):
        with TestClient(app) as test_client:
            yield test_client

    app.dependency_overrides.pop(get_redis, None)
    app.dependency_overrides.pop(get_current_user, None)


@pytest.fixture
def unauth_client(db_session):
    """
    TestClient with no auth override — returns 401 on protected routes.
    Used to verify unauthenticated access is rejected.
    """
    fake = fakeredis.aioredis.FakeRedis(decode_responses=True)
    app.dependency_overrides[get_redis] = lambda: fake

    with (
        patch("app.core.fastapi.init_redis", new_callable=AsyncMock),
        patch("app.core.fastapi.close_redis", new_callable=AsyncMock),
    ):
        with TestClient(app, raise_server_exceptions=False) as test_client:
            yield test_client

    app.dependency_overrides.pop(get_redis, None)
