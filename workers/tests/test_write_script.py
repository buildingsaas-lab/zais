"""The write_script job: it writes, pauses for review, and carries on with the answer."""

import uuid
from collections.abc import AsyncIterator
from pathlib import Path

import psycopg
import pytest
from pydantic import BaseModel
from redis.asyncio import Redis
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from api.db.models import (
    Fact,
    Job,
    JobKind,
    Scene,
    Source,
    SourceKind,
    Topic,
    Verdict,
    Video,
    VideoFormat,
    VoiceProvider,
)
from api.jobs import answer_review, latest_video_job, start_job
from api.status import Status
from graph.checkpointer import open_checkpointer
from graph.schemas import ShortPlans
from graph.tests.fakes import ScriptedModels
from graph.tests.samples import SHORT_PLAN, first_draft, short_draft
from render.tests.fakes import FakeRenderer
from research.tests.fakes import FakeResearch
from voice.tests.fakes import FakeVoice
from workers import runner
from workers.context import Services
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
    replies: list[BaseModel | str] = [*first_draft(), *first_draft()]
    return ScriptedModels(replies, model="ollama:qwen3:8b")  # priced at $0


@pytest.fixture
async def services(
    database_url: str, models: ScriptedModels, tmp_path: Path
) -> AsyncIterator[Services]:
    voice = FakeVoice()
    async with open_checkpointer(database_url) as checkpointer:
        yield Services(
            checkpointer=checkpointer,
            models=models,
            research=FakeResearch(),
            media=MemoryStore(),
            voices={VoiceProvider.KOKORO: voice},
            transcriber=voice,
            renderer=FakeRenderer(),
            work_dir=tmp_path,
        )


async def no_wait(_seconds: float) -> None:
    pass


@pytest.fixture
async def video(sessionmaker: async_sessionmaker[AsyncSession], db: psycopg.Connection) -> Video:
    """A planned video of 2 sections, and a topic with 2 supported facts."""
    async with sessionmaker() as session:
        topic = Topic(title="LangGraph human-in-the-loop", target_minutes=2)
        sources = [
            Source(
                url=f"https://docs.test/{n}",
                kind=SourceKind.DOCS,
                title=f"Doc {n}",
                content_hash="h",
            )
            for n in (1, 2)
        ]
        video = Video(
            topic=topic,
            title="Pausing a graph for review",
            plan={"outcomes": ["Pause a graph"], "outline": ["Why pause", "How to resume"]},
        )
        session.add_all([topic, *sources, video])
        await session.flush()
        session.add_all(
            Fact(
                topic_id=topic.id,
                position=n,
                kind=SourceKind.DOCS,
                question="Q",
                claim=f"Fact {n}",
                source_id=source.id,
                verdict=Verdict.SUPPORTED,
                verdict_reason="Stated",
            )
            for n, source in enumerate(sources, start=1)
        )
        await session.commit()
        return video


async def run(
    job_id: uuid.UUID,
    sessionmaker: async_sessionmaker[AsyncSession],
    redis: Redis,
    services: Services,
) -> Job:
    await runner.run_job(job_id, sessionmaker, redis, no_wait, services)
    async with sessionmaker() as session:
        job = await session.get(Job, job_id)
        assert job is not None
        return job


async def scenes(sessionmaker: async_sessionmaker[AsyncSession], video: Video) -> list[Scene]:
    async with sessionmaker() as session:
        found = await session.scalars(
            select(Scene).where(Scene.video_id == video.id).order_by(Scene.position)
        )
        return list(found)


async def answer(
    sessionmaker: async_sessionmaker[AsyncSession],
    redis: Redis,
    job: Job,
    action: str,
    note: str = "",
) -> None:
    async with sessionmaker() as session:
        saved = await session.get(Job, job.id)
        assert saved is not None
        await answer_review(session, redis, saved, action, note, max_revisions=2)


async def write(
    sessionmaker: async_sessionmaker[AsyncSession],
    redis: Redis,
    services: Services,
    video: Video,
    shorts: bool = False,
) -> Job:
    async with sessionmaker() as session:
        job = await start_job(
            session,
            redis,
            JobKind.WRITE_SCRIPT,
            1.0,
            video.topic_id,
            params={"shorts": True} if shorts else None,
            video_id=video.id,
        )
    return await run(job.id, sessionmaker, redis, services)


async def shorts_of(sessionmaker: async_sessionmaker[AsyncSession], video: Video) -> list[Video]:
    async with sessionmaker() as session:
        found = await session.scalars(
            select(Video).where(Video.parent_id == video.id).order_by(Video.episode)
        )
        return list(found)


async def test_a_written_script_waits_for_review_with_its_scenes_saved(
    sessionmaker: async_sessionmaker[AsyncSession], redis: Redis, services: Services, video: Video
) -> None:
    job = await write(sessionmaker, redis, services, video)

    assert (job.status, job.stop_reason, job.finished_at) == (Status.NEEDS_YOU, "review", None)
    assert job.params["revisions"] == 0
    saved = await scenes(sessionmaker, video)
    assert [(s.position, s.section, s.status) for s in saved] == [
        (1, "Why pause", Status.NEEDS_YOU),
        (2, "How to resume", Status.NEEDS_YOU),
    ]
    assert saved[0].claims[0]["text"] == "Fact 1"
    assert saved[0].flagged_sentences == ["Interrupt word word word word."]
    assert len(saved[0].narration_hash) == 64


async def test_approving_finishes_with_the_reviewers_edits(
    sessionmaker: async_sessionmaker[AsyncSession],
    redis: Redis,
    services: Services,
    video: Video,
    db: psycopg.Connection,
) -> None:
    job = await write(sessionmaker, redis, services, video)
    db.execute("UPDATE scenes SET narration = 'My own words.' WHERE position = 1")

    await answer(sessionmaker, redis, job, "approve")
    job = await run(job.id, sessionmaker, redis, services)

    assert (job.status, job.stop_reason) == (Status.DONE, "done")
    saved = await scenes(sessionmaker, video)
    assert [(s.narration, s.status) for s in saved][0] == ("My own words.", Status.DONE)
    assert "review" not in job.params
    async with sessionmaker() as session:
        voiceover = await latest_video_job(session, video.id, JobKind.VOICEOVER)
    assert voiceover is not None and voiceover.status == Status.NOT_STARTED  # queued next


async def test_requested_changes_write_a_new_draft_for_review(
    sessionmaker: async_sessionmaker[AsyncSession],
    redis: Redis,
    services: Services,
    video: Video,
    models: ScriptedModels,
) -> None:
    job = await write(sessionmaker, redis, services, video)

    await answer(sessionmaker, redis, job, "revise", note="Less jargon")
    job = await run(job.id, sessionmaker, redis, services)

    assert (job.status, job.stop_reason) == (Status.NEEDS_YOU, "review")
    assert job.params["revisions"] == 1
    assert "Less jargon" in models.calls[4][0].content
    assert len(await scenes(sessionmaker, video)) == 2


async def test_shorts_are_made_from_the_first_draft_and_their_scripts_queued(
    sessionmaker: async_sessionmaker[AsyncSession],
    redis: Redis,
    services: Services,
    video: Video,
    models: ScriptedModels,
) -> None:
    second = SHORT_PLAN.model_copy(update={"title": "Resume with Command", "scenes": [2]})
    models.replies.append(ShortPlans(shorts=[SHORT_PLAN, second]))

    job = await write(sessionmaker, redis, services, video, shorts=True)

    assert (job.status, job.stop_reason) == (Status.NEEDS_YOU, "review")  # the long script
    shorts = await shorts_of(sessionmaker, video)
    assert [(s.episode, s.title, s.format) for s in shorts] == [
        (1, SHORT_PLAN.title, VideoFormat.SHORT),
        (2, "Resume with Command", VideoFormat.SHORT),
    ]
    assert shorts[0].plan is not None and shorts[0].plan["short"]["hook"] == SHORT_PLAN.hook
    assert shorts[1].plan is not None and shorts[1].plan["excerpt"][0].startswith("Resuming")
    async with sessionmaker() as session:
        for short in shorts:
            queued = await latest_video_job(session, short.id, JobKind.WRITE_SCRIPT)
            assert queued is not None and queued.status == Status.NOT_STARTED


async def test_a_short_is_written_from_its_moment_for_its_own_review(
    sessionmaker: async_sessionmaker[AsyncSession],
    redis: Redis,
    services: Services,
    video: Video,
    models: ScriptedModels,
) -> None:
    models.replies.append(ShortPlans(shorts=[SHORT_PLAN]))
    await write(sessionmaker, redis, services, video, shorts=True)
    [short] = await shorts_of(sessionmaker, video)
    models.replies[:] = short_draft(40, 40, 30)
    models.calls.clear()

    async with sessionmaker() as session:
        queued = await latest_video_job(session, short.id, JobKind.WRITE_SCRIPT)
    assert queued is not None
    job = await run(queued.id, sessionmaker, redis, services)

    assert (job.status, job.stop_reason) == (Status.NEEDS_YOU, "review")
    saved = await scenes(sessionmaker, short)
    assert [(s.position, s.section) for s in saved] == [(1, "Short"), (2, "Short"), (3, "Short")]
    prompt = str(models.calls[0][0].content)
    assert SHORT_PLAN.hook in prompt and '"Pausing a graph for review"' in prompt
    assert "Pausing word" in prompt  # the long script's narration it comes from
    assert await shorts_of(sessionmaker, short) == []  # a short never makes shorts


async def test_a_stand_alone_short_is_written_from_the_facts_alone(
    sessionmaker: async_sessionmaker[AsyncSession],
    redis: Redis,
    services: Services,
    video: Video,
    models: ScriptedModels,
) -> None:
    """A shorts-only topic's short has no long video: no excerpt, and no "full video" line."""
    idea = SHORT_PLAN.model_dump(mode="json", exclude={"scenes"})
    async with sessionmaker() as session:
        short = Video(
            topic_id=video.topic_id,
            episode=2,
            format=VideoFormat.SHORT,
            title=SHORT_PLAN.title,
            plan={"outcomes": [SHORT_PLAN.idea], "outline": ["Short"], "short": idea},
        )
        session.add(short)
        await session.commit()
    models.replies[:] = short_draft(40, 40, 30)

    job = await write(sessionmaker, redis, services, short, shorts=True)

    assert (job.status, job.stop_reason) == (Status.NEEDS_YOU, "review")
    assert [s.section for s in await scenes(sessionmaker, short)] == ["Short"] * 3
    prompt = str(models.calls[0][0].content)
    assert SHORT_PLAN.hook in prompt and "there is no long video" in prompt
    assert "full video" not in prompt and "Fact 1" in prompt
    assert await shorts_of(sessionmaker, short) == []
