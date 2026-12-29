from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Literal

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from api.config import Settings, get_settings
from api.db.session import make_engine, make_sessionmaker
from api.routers import jobs, logos, render, research, topics, videos, voiceover, workers
from api.storage import S3Store
from workers.queue import connect_redis


class HealthResponse(BaseModel):
    status: Literal["ok"]


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        engine = make_engine(settings.database_url)
        app.state.settings = settings
        app.state.sessionmaker = make_sessionmaker(engine)
        app.state.redis = connect_redis(settings.redis_url)
        app.state.media = S3Store.from_settings(settings)
        yield
        await app.state.redis.aclose()
        await engine.dispose()

    app = FastAPI(title="Zais API", lifespan=lifespan)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[settings.web_origin],
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.get("/health")
    def health() -> HealthResponse:
        return HealthResponse(status="ok")

    app.include_router(topics.router)
    app.include_router(research.router)
    app.include_router(videos.router)
    app.include_router(voiceover.router)
    app.include_router(render.router)
    app.include_router(logos.router)
    app.include_router(jobs.router)
    app.include_router(workers.router)
    return app


app = create_app()
