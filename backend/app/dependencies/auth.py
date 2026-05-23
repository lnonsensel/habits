import redis.asyncio as aioredis
from fastapi import Cookie, Depends, HTTPException, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy.orm import Session

from app.core.database import get_session
from app.crud.users import users_crud
from app.models.user import User
from app.services.auth.jwt_service import decode_access_token
from app.services.redis.client import get_redis

_bearer = HTTPBearer(auto_error=False)

_BLACKLIST_PREFIX = "jwt:blacklist:"


async def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer),
    access_token: str | None = Cookie(default=None),
    db: Session = Depends(get_session),
    redis: aioredis.Redis = Depends(get_redis),
) -> User:
    # Authorization header takes precedence; httpOnly cookie is the fallback.
    raw_token = (credentials.credentials if credentials else None) or access_token
    if not raw_token:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Not authenticated")

    try:
        payload = decode_access_token(raw_token)
    except ValueError:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid or expired token")

    user_id: str | None = payload.get("sub")
    if not user_id:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token payload")

    jti: str | None = payload.get("jti")
    if jti and await redis.exists(f"{_BLACKLIST_PREFIX}{jti}"):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Token has been revoked")

    user = users_crud.get(db, user_id)
    if not user:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User not found")
    return user
