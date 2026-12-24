import uuid
from collections.abc import AsyncIterator
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Header, Request, status
from fastapi.sse import EventSourceResponse, ServerSentEvent
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from api.db.models import JobKind
from api.deps import RedisClient, Session
from api.jobs import cancel_job, get_job, job_detail, resume_job, start_job
from api.schemas.jobs import JobDetail, JobResume, RenderDemoCreate
from workers import events

router = APIRouter(prefix="/jobs", tags=["jobs"])

Responses = dict[int | str, dict[str, Any]]
NOT_FOUND: Responses = {404: {"description": "Job not found"}}
NOT_FOUND_OR_CONFLICT: Responses = {
    **NOT_FOUND,
    409: {"description": "The job can't do that in its current state"},
}


@router.get("/{job_id}", responses=NOT_FOUND)
async def read_job(job_id: uuid.UUID, session: Session, redis: RedisClient) -> JobDetail:
    """The job and every event it has sent so far."""
    return await job_detail(redis, await get_job(session, job_id))


async def existing_job_id(job_id: uuid.UUID, request: Request) -> uuid.UUID:
    """404 before the stream starts, without holding a DB session open while it runs."""
    sessionmaker: async_sessionmaker[AsyncSession] = request.app.state.sessionmaker
    async with sessionmaker() as session:
        await get_job(session, job_id)
    return job_id


@router.get("/{job_id}/events", response_class=EventSourceResponse, responses=NOT_FOUND)
async def stream_job_events(
    job_id: Annotated[uuid.UUID, Depends(existing_job_id)],
    redis: RedisClient,
    after: str = "0-0",
    last_event_id: Annotated[str | None, Header()] = None,
) -> AsyncIterator[ServerSentEvent]:
    """The job's events as they happen (SSE), until it is done or failed.

    Starts after `after` (an event id from `GET /jobs/{id}`); a reconnecting browser sends
    `Last-Event-ID` instead and carries on from there. Each event's `data` is a JobEvent.
    """
    async for record in events.follow(redis, job_id, after=last_event_id or after):
        yield ServerSentEvent(data=record.event, id=record.id)


@router.post("/{job_id}/cancel", responses=NOT_FOUND_OR_CONFLICT)
async def cancel(job_id: uuid.UUID, session: Session, redis: RedisClient) -> JobDetail:
    job = await get_job(session, job_id)
    await cancel_job(session, redis, job)
    return await job_detail(redis, job)


@router.post("/{job_id}/resume", responses=NOT_FOUND_OR_CONFLICT)
async def resume(
    job_id: uuid.UUID, body: JobResume, session: Session, redis: RedisClient
) -> JobDetail:
    """Continue a job that paused over budget, with a higher budget."""
    job = await get_job(session, job_id)
    await resume_job(session, redis, job, body.budget_usd)
    return await job_detail(redis, job)


@router.post("/render-demo", status_code=status.HTTP_201_CREATED)
async def start_render_demo(
    body: RenderDemoCreate, request: Request, session: Session, redis: RedisClient
) -> JobDetail:
    """Start a dummy render job for the Render screen's critic log. Replaced by real renders
    (`POST /videos/{id}/renders`) in M8, once videos live in the database."""
    budget = request.app.state.settings.job_budget_usd
    job = await start_job(
        session, redis, JobKind.RENDER, budget, params={"scene_position": body.scene_position}
    )
    return await job_detail(redis, job)
