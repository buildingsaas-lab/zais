from collections.abc import AsyncIterator
from typing import Any

import psycopg
import pytest
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from api.db.models import Job, JobKind
from api.db.session import make_engine, make_sessionmaker
from api.jobs import resume_job, start_job
from api.schemas.jobs import JobEvent, LogEvent, RenderAttemptEvent, StepEvent
from api.status import Status
from workers import events, runner
from workers.context import JobContext
from workers.queue import connect_redis

pytestmark = [pytest.mark.db, pytest.mark.redis, pytest.mark.anyio]


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture
async def sessionmaker(
    database_url: str, db: psycopg.Connection
) -> AsyncIterator[async_sessionmaker[AsyncSession]]:
    engine = make_engine(database_url)
    yield make_sessionmaker(engine)
    await engine.dispose()


@pytest.fixture
async def redis(redis_url: str) -> AsyncIterator[Redis]:
    client = connect_redis(redis_url)
    yield client
    await client.aclose()


async def no_wait(_seconds: float) -> None:
    """Dummy jobs pause between moments; tests don't."""


async def new_job(
    sessionmaker: async_sessionmaker[AsyncSession],
    redis: Redis,
    kind: JobKind = JobKind.ANALYZE_TOPIC,
    budget_usd: float = 1.0,
    **params: Any,
) -> Job:
    async with sessionmaker() as session:
        return await start_job(session, redis, kind, budget_usd, params=params)


async def run(job: Job, sessionmaker: async_sessionmaker[AsyncSession], redis: Redis) -> Job:
    await runner.run_job(job.id, sessionmaker, redis, pause=no_wait)
    async with sessionmaker() as session:
        saved = await session.get(Job, job.id)
        assert saved is not None
        return saved


async def sent(redis: Redis, job: Job) -> list[JobEvent]:
    return [record.event for record in await events.history(redis, job.id)]


def log_titles(job_events: list[JobEvent]) -> list[str]:
    return [event.title for event in job_events if isinstance(event, LogEvent)]


async def test_analysis_runs_to_done(
    sessionmaker: async_sessionmaker[AsyncSession], redis: Redis
) -> None:
    job = await run(await new_job(sessionmaker, redis), sessionmaker, redis)

    assert (job.status, job.stop_reason, job.progress) == (Status.DONE, "done", 1)
    assert job.started_at and job.finished_at
    assert 0.3 < job.cost_usd < 1  # priced from the demo model's token usage
    assert job.input_tokens > 0 and job.output_tokens > 0

    job_events = await sent(redis, job)
    assert events.is_final(job_events[-1])
    steps = [(e.step, e.status) for e in job_events if isinstance(e, StepEvent)]
    assert steps[-1] == ("plan", Status.NEEDS_YOU)


async def test_over_budget_pauses_then_resumes_without_repeating_steps(
    sessionmaker: async_sessionmaker[AsyncSession], redis: Redis
) -> None:
    job = await run(await new_job(sessionmaker, redis, budget_usd=0.05), sessionmaker, redis)

    assert (job.status, job.stop_reason) == (Status.NEEDS_YOU, "over_budget")
    assert job.finished_at is None
    assert job.cost_usd > 0.05
    paused_at = job.step

    async with sessionmaker() as session:
        saved = await session.get(Job, job.id)
        assert saved is not None
        await resume_job(session, redis, saved, budget_usd=5)
    job = await run(job, sessionmaker, redis)

    assert (job.status, job.stop_reason) == (Status.DONE, "done")
    titles = log_titles(await sent(redis, job))
    assert len(titles) == len(set(titles)), "a resumed job must not redo finished steps"
    assert paused_at in {"plan_questions", "web_search"}


async def test_cancel_stops_the_job_at_its_next_step(
    sessionmaker: async_sessionmaker[AsyncSession], redis: Redis, db: psycopg.Connection
) -> None:
    job = await new_job(sessionmaker, redis)
    db.execute("UPDATE jobs SET cancel_requested = true WHERE id = %s", (job.id,))

    job = await run(job, sessionmaker, redis)

    assert (job.status, job.stop_reason, job.step) == (Status.FAILED, "cancelled", "start")


async def test_a_crashing_handler_fails_the_job_with_its_error(
    sessionmaker: async_sessionmaker[AsyncSession],
    redis: Redis,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def broken(_ctx: JobContext) -> None:
        raise RuntimeError("frame grabber crashed")

    monkeypatch.setitem(runner.HANDLERS, JobKind.RENDER, broken)

    job = await run(await new_job(sessionmaker, redis, JobKind.RENDER), sessionmaker, redis)

    assert (job.status, job.stop_reason) == (Status.FAILED, "error")
    assert job.error == "frame grabber crashed"


async def test_a_job_that_is_not_runnable_is_skipped(
    sessionmaker: async_sessionmaker[AsyncSession], redis: Redis, db: psycopg.Connection
) -> None:
    job = await new_job(sessionmaker, redis)
    db.execute("UPDATE jobs SET status = 'failed' WHERE id = %s", (job.id,))

    await run(job, sessionmaker, redis)

    assert len(await sent(redis, job)) == 1  # just "Queued"


async def test_render_critic_passes_on_the_second_try(
    sessionmaker: async_sessionmaker[AsyncSession], redis: Redis
) -> None:
    job = await new_job(sessionmaker, redis, JobKind.RENDER, scene_position=4)

    job = await run(job, sessionmaker, redis)

    job_events = await sent(redis, job)
    attempts = [e for e in job_events if isinstance(e, RenderAttemptEvent)]
    assert [(a.scene_position, a.attempt, a.max_attempts) for a in attempts] == [
        (4, 1, 3),
        (4, 2, 3),
    ]
    assert log_titles(job_events)[-1] == "Try 2 passed"
    assert job.status == Status.DONE
