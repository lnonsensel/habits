import os
import secrets
from typing import Optional

import redis.asyncio as aioredis
from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPBasic, HTTPBasicCredentials

from app.core.ip import get_client_ip
from app.services.redis.client import get_redis
from app.services.redis.rate_limit import RateLimitService

# auto_error=False — suppress WWW-Authenticate: Basic header so the browser
# doesn't intercept the 401 with its native dialog instead of the React form.
_security = HTTPBasic(auto_error=False)


async def require_admin(
    request: Request,
    credentials: Optional[HTTPBasicCredentials] = Depends(_security),
    redis: aioredis.Redis = Depends(get_redis),
) -> None:
    """Shared admin gate: rate-limited Basic Auth.

    5 attempts per IP per 10 minutes.  RateLimitExceededError (AppError 429)
    propagates to the global exception handler automatically.
    """
    ip = get_client_ip(request)
    await RateLimitService(redis).check(
        key=f"rate:admin:{ip}",
        limit=5,
        window=600,
    )

    expected_user = os.getenv("ADMIN_USERNAME", "")
    expected_pass = os.getenv("ADMIN_PASSWORD", "")
    if not expected_user or not expected_pass:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Admin not configured",
        )

    ok = (
        credentials is not None
        and secrets.compare_digest(credentials.username.encode(), expected_user.encode())
        and secrets.compare_digest(credentials.password.encode(), expected_pass.encode())
    )
    if not ok:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED)
