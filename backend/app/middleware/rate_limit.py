import os
import time
import logging

from fastapi import Request
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.types import ASGIApp

from app.services.redis.client import get_redis

logger = logging.getLogger(__name__)

# Global limit: configurable via env, default 200 req/min per IP
_GLOBAL_LIMIT = int(os.getenv("GLOBAL_RATE_LIMIT", "200"))
_GLOBAL_WINDOW = int(os.getenv("GLOBAL_RATE_WINDOW", "60"))

# Paths exempt from global rate limiting (health/metrics endpoints)
_EXEMPT_PREFIXES = ("/api/health", "/metrics", "/docs", "/redoc", "/openapi.json")


class GlobalRateLimitMiddleware(BaseHTTPMiddleware):
    """Per-IP sliding-window rate limit applied to every route.

    Fails open (allows the request) when Redis is unavailable so that a
    Redis outage never takes down the API.  Per-endpoint stricter limits
    on /auth/* are applied separately in the router layer.
    """

    def __init__(self, app: ASGIApp) -> None:
        super().__init__(app)

    async def dispatch(self, request: Request, call_next):
        if any(request.url.path.startswith(p) for p in _EXEMPT_PREFIXES):
            return await call_next(request)

        client_ip = (
            request.headers.get("X-Real-IP")
            or request.headers.get("X-Forwarded-For", "").split(",")[0].strip()
            or (request.client.host if request.client else "unknown")
        )
        key = f"rate:global:{client_ip}"

        try:
            redis = get_redis()
            now = time.time()
            pipe = redis.pipeline()
            pipe.zremrangebyscore(key, 0, now - _GLOBAL_WINDOW)
            pipe.zadd(key, {str(now): now})
            pipe.zcard(key)
            pipe.expire(key, _GLOBAL_WINDOW)
            results = await pipe.execute()
            count: int = results[2]

            if count > _GLOBAL_LIMIT:
                return JSONResponse(
                    status_code=429,
                    content={"detail": "Too many requests", "type": "RateLimitExceeded"},
                    headers={"Retry-After": str(_GLOBAL_WINDOW)},
                )
        except Exception:
            # Fail open — Redis unavailable should not block legitimate traffic
            logger.warning("Global rate limiter unavailable, skipping check for %s", client_ip)

        return await call_next(request)
