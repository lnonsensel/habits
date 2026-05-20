from enum import Enum
from typing import List, Optional, Type
from uuid import UUID

import redis.asyncio as aioredis
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.database import get_session
from app.crud.base import CRUDBase
from app.dependencies.auth import get_current_user
from app.models.user import User
from app.services.redis.cache import CacheService
from app.services.redis.client import get_redis

_MAX_LIMIT = 200


def _owns(obj, current_user: User) -> bool:
    """Return True if obj is owned by current_user (or has no user_id field)."""
    owner = getattr(obj, "user_id", None)
    return owner is None or owner == current_user.id


def create_crud_router(
    prefix: str,
    crud: CRUDBase,
    create_schema: Type,
    response_schema: Type,
    update_schema: Type,
    tags: Optional[list[str | Enum]] = None,
    current_user_is_resource: bool = False,
):
    """
    current_user_is_resource=True  → used for the /users route where the resource
    IS the user; restricts every operation to the authenticated user's own record.
    """
    if tags is None:
        tags = []
    router = APIRouter(prefix=prefix, tags=tags)
    cache_ns = prefix.strip("/")

    @router.post("/", response_model=response_schema, status_code=201)
    async def create(
        obj_in: create_schema,
        db: Session = Depends(get_session),
        redis: aioredis.Redis = Depends(get_redis),
        current_user: User = Depends(get_current_user),
    ):
        if current_user_is_resource:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Use /auth/register/")
        if hasattr(obj_in, "user_id"):
            obj_in = obj_in.model_copy(update={"user_id": current_user.id})
        result = crud.create(db, obj_in)
        await CacheService(redis).invalidate_prefix(f"{cache_ns}:list")
        return result

    @router.get("/", response_model=List[response_schema])
    async def read_multi(
        skip: int = 0,
        limit: int = 100,
        habit_id: Optional[UUID] = None,
        goal_id: Optional[UUID] = None,
        db: Session = Depends(get_session),
        redis: aioredis.Redis = Depends(get_redis),
        current_user: User = Depends(get_current_user),
    ):
        limit = min(limit, _MAX_LIMIT)
        user_id = current_user.id

        cache = CacheService(redis)
        key = f"{cache_ns}:list:{user_id}:{habit_id}:{goal_id}:{skip}:{limit}"
        cached = await cache.get(key)
        if cached is not None:
            return cached

        if current_user_is_resource:
            result = [crud.get(db, id=str(user_id))]
            result = [r for r in result if r is not None]
        else:
            result = crud.get_multi(
                db, skip=skip, limit=limit,
                user_id=user_id, habit_id=habit_id, goal_id=goal_id,
            )

        serialized = [
            response_schema.model_validate(item).model_dump(mode="json")
            for item in result
        ]
        await cache.set(key, serialized, ttl=60)
        return result

    @router.get("/{item_id}", response_model=response_schema)
    async def read_one(
        item_id: str,
        db: Session = Depends(get_session),
        redis: aioredis.Redis = Depends(get_redis),
        current_user: User = Depends(get_current_user),
    ):
        if current_user_is_resource and item_id != str(current_user.id):
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied")

        cache = CacheService(redis)
        key = f"{cache_ns}:item:{item_id}"
        cached = await cache.get(key)
        if cached is not None:
            return cached

        obj = crud.get(db, id=item_id)
        if not obj:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND)
        if not current_user_is_resource and not _owns(obj, current_user):
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied")

        await cache.set(
            key,
            response_schema.model_validate(obj).model_dump(mode="json"),
            ttl=300,
        )
        return obj

    @router.put("/{item_id}", response_model=response_schema)
    async def update(
        item_id: str,
        obj_in: update_schema,
        db: Session = Depends(get_session),
        redis: aioredis.Redis = Depends(get_redis),
        current_user: User = Depends(get_current_user),
    ):
        if current_user_is_resource and item_id != str(current_user.id):
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied")

        if not current_user_is_resource:
            obj = crud.get(db, id=item_id)
            if not obj:
                raise HTTPException(status_code=status.HTTP_404_NOT_FOUND)
            if not _owns(obj, current_user):
                raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied")

        result = crud.update(db, id=item_id, obj_in=obj_in)
        cache = CacheService(redis)
        await cache.delete(f"{cache_ns}:item:{item_id}")
        await cache.invalidate_prefix(f"{cache_ns}:list")
        return result

    @router.delete("/{item_id}", response_model=response_schema)
    async def delete(
        item_id: str,
        db: Session = Depends(get_session),
        redis: aioredis.Redis = Depends(get_redis),
        current_user: User = Depends(get_current_user),
    ):
        if current_user_is_resource and item_id != str(current_user.id):
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied")

        if not current_user_is_resource:
            obj = crud.get(db, id=item_id)
            if not obj:
                raise HTTPException(status_code=status.HTTP_404_NOT_FOUND)
            if not _owns(obj, current_user):
                raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied")

        result = crud.delete(db, id=item_id)
        cache = CacheService(redis)
        await cache.delete(f"{cache_ns}:item:{item_id}")
        await cache.invalidate_prefix(f"{cache_ns}:list")
        return result

    return router
