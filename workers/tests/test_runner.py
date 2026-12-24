from collections.abc import AsyncIterator
from typing import Any

import psycopg
import pytest
from pydantic import BaseModel
from redis.asyncio import Redis
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from api.db.models import (
    EMBEDDING_SIZE,
    Fact,
    Job,
    JobKind,
    Topic,
    TopicSource,
    Video,
    VoiceProvider,
)
from api.jobs import resume_job, start_job
from api.schemas.jobs import (
    DecisionEvent,
    JobEvent,
    LogEvent,
    RenderAttemptEvent,
    ResearchTotalsEvent,
    StepEvent,
)
from api.status import Status
from graph.checkpointer import open_checkpointer
from graph.tests.fakes import ScriptedModels
from graph.tests.samples import SERIES, episode_plan, extracted, research_plan, verdicts
from research.store import SourceStore
from research.tests.fakes import FakeResearch, WordEmbeddings
from voice.tests.fakes import FakeVoice
from workers import events, runner
from workers.context import JobContext, Services
from workers.queue import connect_redis
from workers.tests.fakes import MemoryStore

pytestmark = [pytest.mark.db, pytest.mark.redis, pytest.mark.anyio]


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture
async def redis(redis_url: str) -> AsyncIterator[Redis]:
    client = connect_redis(redis_url)
    yield client
    await client.aclose()


@pytest.fixture
def models() -> ScriptedModels:
    """A whole analysis of a 3-video series: 6 LLM calls. Priced like a cloud model, so a small
    budget can run out: 10k in + 1k out = $0.045 a call."""
    replies: list[BaseModel | str] = [
        SERIES,
        research_plan("web", "docs"),
        extracted(1, 2),
        extracted(1, 2),
        verdicts("supported", "supported", "supported", "supported"),
        episode_plan(3),
    ]
    return ScriptedModels(replies, model="demo-cloud", tokens_per_reply=(10_000, 1_000))


@pytest.fixture
async def services(
    database_url: str, models: ScriptedModels, sessionmaker: async_sessionmaker[AsyncSession]
) -> AsyncIterator[Services]:
    store = SourceStore(sessionmaker, WordEmbeddings(EMBEDDING_SIZE))
    async with open_checkpointer(database_url) as checkpointer:
        voice = FakeVoice()
        yield Services(
            checkpointer=checkpointer,
            models=models,
            research=FakeResearch(store=store),
            media=MemoryStore(),
            voices={VoiceProvider.KOKORO: voice},
            transcriber=voice,
        )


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
        topic = Topic(title="LangGraph human-in-the-loop", target_minutes=25, videos=[])
        session.add(topic)
        await session.commit()
        return await start_job(session, redis, kind, budget_usd, topic.id, params=params)


async def run(
    job: Job,
    sessionmaker: async_sessionmaker[AsyncSession],
    redis: Redis,
    services: Services,
) -> Job:
    await runner.run_job(job.id, sessionmaker, redis, no_wait, services)
    async with sessionmaker() as session:
        saved = await session.get(Job, job.id)
        assert saved is not None
        return saved


async def sent(redis: Redis, job: Job) -> list[JobEvent]:
    return [record.event for record in await events.history(redis, job.id)]


def log_titles(job_events: list[JobEvent]) -> list[str]:
    return [event.title for event in job_events if isinstance(event, LogEvent)]


async def test_analysis_decides_researches_and_plans_the_topic(
    sessionmaker: async_sessionmaker[AsyncSession], redis: Redis, services: Services
) -> None:
    job = await run(await new_job(sessionmaker, redis), sessionmaker, redis, services)

    assert (job.status, job.stop_reason, job.progress) == (Status.DONE, "done", 1)
    assert (job.input_tokens, job.output_tokens) == (60_000, 6_000)
    assert job.cost_usd == pytest.approx(0.27)

    job_events = await sent(redis, job)
    assert events.is_final(job_events[-1])
    decision = next(e for e in job_events if isinstance(e, DecisionEvent))
    assert (decision.format, decision.videos, len(decision.signals)) == ("series", 3, 4)
    steps = [e.step for e in job_events if isinstance(e, StepEvent) and e.status == Status.DONE]
    assert steps == ["analyze", "research", "fact_check", "plan"]
    totals = [e for e in job_events if isinstance(e, ResearchTotalsEvent)]
    assert (totals[-1].sources, totals[-1].facts) == (4, 4)

    async with sessionmaker() as session:
        topic = await session.get(Topic, job.topic_id)
        assert topic is not None and topic.decision is not None
        assert (topic.format, topic.decision["videos"]) == ("series", 3)
        assert topic.fact_check_note == "All 4 facts supported in round 1"
        facts = (await session.scalars(select(Fact).order_by(Fact.position))).all()
        assert [(f.position, f.verdict, f.source_id is not None) for f in facts] == [
            (n, "supported", True) for n in range(1, 5)
        ]
        linked = await session.scalar(select(func.count()).select_from(TopicSource))
        assert linked == 4
        videos = (await session.scalars(select(Video).order_by(Video.episode))).all()
        assert [(v.episode, v.title) for v in videos] == [
            (1, "Video 1"),
            (2, "Video 2"),
            (3, "Video 3"),
        ]
        assert videos[0].plan == {
            "outcomes": ["Do thing 1"],
            "outline": ["Intro", "Build", "Recap"],
        }


async def test_over_budget_pauses_then_resumes_from_the_checkpoint(
    sessionmaker: async_sessionmaker[AsyncSession],
    redis: Redis,
    services: Services,
    models: ScriptedModels,
) -> None:
    job = await new_job(sessionmaker, redis, budget_usd=0.01)
    job = await run(job, sessionmaker, redis, services)

    assert (job.status, job.stop_reason, job.step) == (
        Status.NEEDS_YOU,
        "over_budget",
        "assess_topic",
    )
    assert job.finished_at is None

    async with sessionmaker() as session:
        saved = await session.get(Job, job.id)
        assert saved is not None
        await resume_job(session, redis, saved, budget_usd=5)
    job = await run(job, sessionmaker, redis, services)

    assert (job.status, job.stop_reason) == (Status.DONE, "done")
    assert len(models.calls) == 6, "a resumed job must not ask the model again"
    titles = log_titles(await sent(redis, job))
    assert len(titles) == len(set(titles)), "a resumed job must not redo finished steps"


async def test_cancel_stops_the_job_at_its_next_step(
    sessionmaker: async_sessionmaker[AsyncSession],
    redis: Redis,
    services: Services,
    db: psycopg.Connection,
) -> None:
    job = await new_job(sessionmaker, redis)
    db.execute("UPDATE jobs SET cancel_requested = true WHERE id = %s", (job.id,))

    job = await run(job, sessionmaker, redis, services)

    assert (job.status, job.stop_reason, job.step) == (Status.FAILED, "cancelled", "assess_topic")


async def test_a_crashing_handler_fails_the_job_with_its_error(
    sessionmaker: async_sessionmaker[AsyncSession],
    redis: Redis,
    services: Services,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def broken(_ctx: JobContext) -> None:
        raise RuntimeError("frame grabber crashed")

    monkeypatch.setitem(runner.HANDLERS, JobKind.RENDER, broken)

    job = await new_job(sessionmaker, redis, JobKind.RENDER)
    job = await run(job, sessionmaker, redis, services)

    assert (job.status, job.stop_reason) == (Status.FAILED, "error")
    assert job.error == "frame grabber crashed"


async def test_a_job_that_is_not_runnable_is_skipped(
    sessionmaker: async_sessionmaker[AsyncSession],
    redis: Redis,
    services: Services,
    db: psycopg.Connection,
) -> None:
    job = await new_job(sessionmaker, redis)
    db.execute("UPDATE jobs SET status = 'failed' WHERE id = %s", (job.id,))

    await run(job, sessionmaker, redis, services)

    assert len(await sent(redis, job)) == 1  # just "Queued"


async def test_render_critic_passes_on_the_second_try(
    sessionmaker: async_sessionmaker[AsyncSession],
    redis: Redis,
    services: Services,
    models: ScriptedModels,
) -> None:
    job = await new_job(sessionmaker, redis, JobKind.RENDER, scene_position=4)

    job = await run(job, sessionmaker, redis, services)

    job_events = await sent(redis, job)
    attempts = [e for e in job_events if isinstance(e, RenderAttemptEvent)]
    assert [(a.scene_position, a.attempt, a.max_attempts) for a in attempts] == [
        (4, 1, 3),
        (4, 2, 3),
    ]
    assert log_titles(job_events)[-1] == "Try 2 passed"
    assert job.status == Status.DONE
    assert models.unloaded == 1, "the LLM is unloaded before media work"
