import os
from datetime import datetime, timezone

import redis.asyncio as aioredis
from fastapi import APIRouter, Cookie, Depends, Request, Response, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy.orm import Session

from app.core.database import get_session
from app.core.ip import get_client_ip
from app.crud.audit_logs import write_audit_log
from app.models.enums import LogAction
from app.schemas.users import LoginRequest, TokenResponse, UserCreate, UserResponse
from app.services.auth.auth_service import AuthService
from app.services.auth.jwt_service import ACCESS_TOKEN_EXPIRE_MINUTES, create_access_token, decode_access_token
from app.services.redis.client import get_redis
from app.services.redis.rate_limit import RateLimitService

auth_router = APIRouter(prefix="/auth", tags=["Authentication"])

_bearer = HTTPBearer(auto_error=False)
_BLACKLIST_PREFIX = "jwt:blacklist:"
_COOKIE_SECURE = os.getenv("COOKIE_SECURE", "true").lower() == "true"


@auth_router.post(
    "/register/",
    response_model=UserResponse,
    status_code=status.HTTP_201_CREATED,
)
async def register(
    user_data: UserCreate,
    request: Request,
    db: Session = Depends(get_session),
    redis: aioredis.Redis = Depends(get_redis),
):
    ip = get_client_ip(request)
    await RateLimitService(redis).check(
        key=f"rate:register:{ip}",
        limit=5,
        window=600,
    )
    return await AuthService(db).register_user(user_data)


@auth_router.post(
    "/login/",
    response_model=TokenResponse,
    status_code=status.HTTP_200_OK,
)
async def login(
    credentials: LoginRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_session),
    redis: aioredis.Redis = Depends(get_redis),
) -> TokenResponse:
    ip = get_client_ip(request)
    await RateLimitService(redis).check(
        key=f"rate:login:{ip}",
        limit=10,
        window=60,
    )
    user = await AuthService(db).login_user(credentials.email, credentials.password)
    write_audit_log(
        db,
        user_id=user.id,
        event=LogAction.LOGIN,
        context={"email": user.email},
        ip=ip,
        user_agent=request.headers.get("user-agent"),
    )
    token = create_access_token({"sub": str(user.id), "email": user.email})

    # Set token in httpOnly cookie so JS cannot read it (XSS-safe).
    # The token is also returned in the body for non-browser API clients.
    response.set_cookie(
        key="access_token",
        value=token,
        httponly=True,
        secure=_COOKIE_SECURE,
        samesite="strict",
        max_age=ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        path="/",
    )
    return TokenResponse(
        access_token=token,
        user=UserResponse.model_validate(user),
    )


@auth_router.post("/logout/", status_code=status.HTTP_204_NO_CONTENT)
async def logout(
    response: Response,
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer),
    access_token: str | None = Cookie(default=None),
    redis: aioredis.Redis = Depends(get_redis),
) -> None:
    raw = (credentials.credentials if credentials else None) or access_token
    if raw:
        try:
            payload = decode_access_token(raw)
            jti = payload.get("jti")
            exp = payload.get("exp")
            if jti and exp:
                ttl = max(int(exp) - int(datetime.now(timezone.utc).timestamp()), 1)
                await redis.set(f"{_BLACKLIST_PREFIX}{jti}", "1", ex=ttl)
        except ValueError:
            pass  # expired / invalid token — nothing to blacklist

    response.delete_cookie(
        key="access_token",
        path="/",
        httponly=True,
        secure=_COOKIE_SECURE,
        samesite="strict",
    )
