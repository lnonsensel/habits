import redis.asyncio as aioredis
from fastapi import APIRouter, Depends, Request, status
from sqlalchemy.orm import Session

from app.core.database import get_session
from app.crud.audit_logs import write_audit_log
from app.models.enums import LogAction
from app.schemas.users import LoginRequest, TokenResponse, UserCreate, UserResponse
from app.services.auth.auth_service import AuthService
from app.services.auth.jwt_service import create_access_token
from app.services.redis.client import get_redis
from app.services.redis.rate_limit import RateLimitService

auth_router = APIRouter(prefix="/auth", tags=["Authentication"])


def _client_ip(request: Request) -> str:
    return (
        request.headers.get("X-Real-IP")
        or request.headers.get("X-Forwarded-For", "").split(",")[0].strip()
        or (request.client.host if request.client else "unknown")
    )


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
    ip = _client_ip(request)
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
    db: Session = Depends(get_session),
    redis: aioredis.Redis = Depends(get_redis),
) -> TokenResponse:
    ip = _client_ip(request)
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
    return TokenResponse(
        access_token=token,
        user=UserResponse.model_validate(user),
    )
