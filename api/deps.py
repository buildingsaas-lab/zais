"""FastAPI dependencies shared by the routers."""

from typing import Annotated

from fastapi import Depends, Request
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession

from api.db.session import get_session
from api.storage import MediaStore


def get_redis(request: Request) -> Redis:
    redis: Redis = request.app.state.redis
    return redis


def get_media(request: Request) -> MediaStore:
    media: MediaStore = request.app.state.media
    return media


Session = Annotated[AsyncSession, Depends(get_session)]
RedisClient = Annotated[Redis, Depends(get_redis)]
Media = Annotated[MediaStore, Depends(get_media)]
