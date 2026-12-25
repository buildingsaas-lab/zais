"""After the voiceover: planning each scene's visuals, then rendering with the critic loop."""

import hashlib
import shutil
from collections.abc import AsyncIterator
from pathlib import Path

import psycopg
import pytest
from redis.asyncio import Redis
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from api.db.models import (
    Job,
    JobKind,
    Render,
    Scene,
    SceneVisual,
    Topic,
    Video,
    VoiceProvider,
)
from api.jobs import start_job
from api.render import render_stage
from api.schemas.jobs import LogEvent, RenderAttemptEvent
from api.status import Status
from graph.schemas import DraftVisual, SceneVisualPlan
from graph.tests.fakes import ScriptedModels
from render.renderer import CheckReport, Finding
from render.tests.fakes import FakeRenderer
from research.tests.fakes import FakeResearch
from voice.tests.fakes import FakeVoice
from workers import events, runner
from workers.context import Services
from workers.queue import connect_redis
from workers.tests.fakes import MemoryStore

pytestmark = [
    pytest.mark.db,
    pytest.mark.redis,
    pytest.mark.anyio,
    pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="needs ffmpeg (brew install ffmpeg)"),
]

SCENES = [
    ("Intro", "A graph can stop and wait for you."),
    ("How it works", "It saves its state in Postgres first."),
]
POINTS = DraftVisual(design="points", points=["It saves its state", "Postgres first"])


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
    return ScriptedModels([], model="ollama:qwen3:8b")  # priced at $0


@pytest.fixture
def renderer() -> FakeRenderer:
    return FakeRenderer()


@pytest.fixture
def store() -> MemoryStore:
    return MemoryStore()


@pytest.fixture
def services(
    models: ScriptedModels, renderer: FakeRenderer, store: MemoryStore, tmp_path: Path
) -> Services:
    voice = FakeVoice()
    return Services(
        checkpointer=None,  # type: ignore[arg-type]  # these jobs run no graph
        models=models,
        research=FakeResearch(),
        media=store,
        voices={VoiceProvider.KOKORO: voice},
        transcriber=voice,
        renderer=renderer,
        work_dir=tmp_path,
    )


@pytest.fixture
async def video(sessionmaker: async_sessionmaker[AsyncSession], db: psycopg.Connection) -> Video:
    """A video whose script of 2 scenes, in 2 sections, is approved."""
    async with sessionmaker() as session:
        video = Video(topic=Topic(title="Human review in LangGraph"), title="Pausing a graph")
        session.add(video)
        await session.flush()
        session.add_all(
            Scene(
                video_id=video.id,
                position=position,
                section=section,
                title=f"Scene {position}",
                narration=text,
                narration_hash=hashlib.sha256(text.encode()).hexdigest(),
                on_screen_text="Wait for a person",
                visual=SceneVisual.SCREEN,  # may be key points
                status=Status.DONE,
            )
            for position, (section, text) in enumerate(SCENES, start=1)
        )
        await session.commit()
        return video


async def no_wait(_seconds: float) -> None:
    pass


async def run(
    sessionmaker: async_sessionmaker[AsyncSession],
    redis: Redis,
    services: Services,
    video: Video,
    kind: JobKind,
) -> Job:
    """Run the video's queued job of this kind, or a new one."""
    async with sessionmaker() as session:
        job = await session.scalar(
            select(Job).where(Job.video_id == video.id, Job.kind == kind, Job.started_at.is_(None))
        ) or await start_job(session, redis, kind, 1.0, video.topic_id, video_id=video.id)
    await runner.run_job(job.id, sessionmaker, redis, no_wait, services)
    async with sessionmaker() as session:
        found = await session.get(Job, job.id)
        assert found is not None
        return found


@pytest.fixture
async def voiced(
    sessionmaker: async_sessionmaker[AsyncSession],
    redis: Redis,
    services: Services,
    video: Video,
) -> Video:
    """The video once its voiceover is made."""
    job = await run(sessionmaker, redis, services, video, JobKind.VOICEOVER)
    assert job.status == Status.DONE
    return video


def plan_every_scene(db: psycopg.Connection, video: Video) -> None:
    """Every scene planned (as if reviewed by hand), in place of the plan job the voiceover
    queued."""
    db.execute("DELETE FROM jobs WHERE video_id = %s AND kind = 'plan_visuals'", (video.id,))
    db.execute(
        "UPDATE scenes SET visual_plan = %s, visual_hash = narration_hash WHERE video_id = %s",
        (SceneVisualPlan(**POINTS.model_dump(exclude={"bars"})).model_dump_json(), video.id),
    )


async def scenes(sessionmaker: async_sessionmaker[AsyncSession], video: Video) -> list[Scene]:
    async with sessionmaker() as session:
        found = await session.scalars(
            select(Scene).where(Scene.video_id == video.id).order_by(Scene.position)
        )
        return list(found)


async def renders(sessionmaker: async_sessionmaker[AsyncSession], video: Video) -> list[Render]:
    async with sessionmaker() as session:
        found = await session.scalars(
            select(Render).where(Render.video_id == video.id).order_by(Render.created_at)
        )
        return list(found)


async def stage(sessionmaker: async_sessionmaker[AsyncSession], video: Video) -> Status:
    async with sessionmaker() as session:
        found = await session.get(Video, video.id)
        assert found is not None
        return await render_stage(session, found)


def titles(render: Render) -> list[str]:
    return [entry["title"] for entry in render.critic_log]


def error_in(scene: str | None) -> CheckReport:
    return CheckReport([Finding("error", "text_overflow", "Text escapes its box", scene)])


async def test_the_voiceover_queues_a_plan_that_fills_every_scene(
    sessionmaker: async_sessionmaker[AsyncSession],
    redis: Redis,
    services: Services,
    voiced: Video,
    models: ScriptedModels,
) -> None:
    models.replies += [POINTS, POINTS.model_copy(update={"points": ["Saved first", "Then"]})]

    job = await run(sessionmaker, redis, services, voiced, JobKind.PLAN_VISUALS)

    planned = await scenes(sessionmaker, voiced)
    assert job.status == Status.DONE and job.input_tokens == 200
    assert [scene.visual_plan["points"] for scene in planned if scene.visual_plan] == [
        ["It saves its state", "Postgres first"],
        ["Saved first", "Then"],
    ]
    assert all(scene.visual_hash == scene.narration_hash for scene in planned)
    assert "key points" in str(models.calls[1][-1].content), "scene 2 knows what scene 1 shows"
    assert await stage(sessionmaker, voiced) == Status.NEEDS_YOU  # ready to render


async def test_planning_again_keeps_plans_that_still_match(
    sessionmaker: async_sessionmaker[AsyncSession],
    redis: Redis,
    services: Services,
    voiced: Video,
    models: ScriptedModels,
    db: psycopg.Connection,
) -> None:
    plan_every_scene(db, voiced)
    db.execute(
        "UPDATE scenes SET narration_hash = 'edited' WHERE video_id = %s AND position = 2",
        (voiced.id,),
    )
    models.replies.append(POINTS)

    job = await run(sessionmaker, redis, services, voiced, JobKind.PLAN_VISUALS)

    logs = [e for r in await events.history(redis, job.id) if isinstance(e := r.event, LogEvent)]
    assert len(models.calls) == 1
    assert [(log.title, log.detail) for log in logs] == [
        ("Scene 1 · Scene 1", "Unchanged, kept"),
        ("Scene 2 · Scene 2", "Key points"),
    ]


async def test_a_render_that_passes_its_checks_is_stored(
    sessionmaker: async_sessionmaker[AsyncSession],
    redis: Redis,
    services: Services,
    voiced: Video,
    models: ScriptedModels,
    store: MemoryStore,
    db: psycopg.Connection,
) -> None:
    plan_every_scene(db, voiced)

    job = await run(sessionmaker, redis, services, voiced, JobKind.RENDER)

    (render,) = await renders(sessionmaker, voiced)
    assert job.status == Status.DONE and job.progress == 1
    assert (render.status, render.attempt, render.stop_reason) == (
        Status.DONE,
        1,
        "passed on try 1",
    )
    assert render.object_key == f"renders/{render.composition_hash}.mp4"
    assert store.objects[render.object_key][1] == "video/mp4"
    assert titles(render) == ["Voice synced", "Try 1 rendering", "Try 1 passed"]
    assert await stage(sessionmaker, voiced) == Status.DONE
    assert models.unloaded >= 1, "the LLM is unloaded before media work"


async def test_a_scene_whose_text_does_not_fit_is_shrunk_and_tried_again(
    sessionmaker: async_sessionmaker[AsyncSession],
    redis: Redis,
    services: Services,
    voiced: Video,
    renderer: FakeRenderer,
    db: psycopg.Connection,
) -> None:
    plan_every_scene(db, voiced)
    renderer.reports = [error_in("s02")]

    job = await run(sessionmaker, redis, services, voiced, JobKind.RENDER)

    (render,) = await renders(sessionmaker, voiced)
    first, second = [scene.visual_plan or {} for scene in await scenes(sessionmaker, voiced)]
    attempts = [
        e.attempt
        for r in await events.history(redis, job.id)
        if isinstance(e := r.event, RenderAttemptEvent)
    ]
    assert (job.status, render.status, render.attempt, attempts) == (
        Status.DONE,
        Status.DONE,
        2,
        [1, 2],
    )
    assert (first["text_scale"], second["text_scale"]) == (1.0, 0.85)
    assert titles(render)[1] == "Try 1 failed the check"
    assert await stage(sessionmaker, voiced) == Status.DONE, "the fix is part of the plan now"


async def test_the_critic_stops_on_an_error_it_cannot_fix(
    sessionmaker: async_sessionmaker[AsyncSession],
    redis: Redis,
    services: Services,
    voiced: Video,
    renderer: FakeRenderer,
    db: psycopg.Connection,
) -> None:
    plan_every_scene(db, voiced)
    renderer.reports = [error_in(None)]

    job = await run(sessionmaker, redis, services, voiced, JobKind.RENDER)

    (render,) = await renders(sessionmaker, voiced)
    assert (job.status, render.status, renderer.renders) == (Status.FAILED, Status.FAILED, 0)
    assert "can't fix" in (render.stop_reason or "") and job.error == render.stop_reason
    assert await stage(sessionmaker, voiced) == Status.FAILED


async def test_the_critic_stops_after_three_tries(
    sessionmaker: async_sessionmaker[AsyncSession],
    redis: Redis,
    services: Services,
    voiced: Video,
    renderer: FakeRenderer,
    db: psycopg.Connection,
) -> None:
    plan_every_scene(db, voiced)
    renderer.reports = [error_in("s01")] * 3

    await run(sessionmaker, redis, services, voiced, JobKind.RENDER)

    (render,) = await renders(sessionmaker, voiced)
    first = (await scenes(sessionmaker, voiced))[0].visual_plan or {}
    assert (render.status, render.attempt, renderer.renders) == (Status.FAILED, 3, 0)
    assert (render.stop_reason or "").startswith("Stopped after 3 tries: text_overflow")
    assert first["text_scale"] == 0.72  # shrunk twice; no fix after the last try


async def test_a_video_that_fails_its_file_checks_is_not_stored(
    sessionmaker: async_sessionmaker[AsyncSession],
    redis: Redis,
    services: Services,
    voiced: Video,
    renderer: FakeRenderer,
    store: MemoryStore,
    db: psycopg.Connection,
) -> None:
    plan_every_scene(db, voiced)
    renderer.silent = True

    job = await run(sessionmaker, redis, services, voiced, JobKind.RENDER)

    (render,) = await renders(sessionmaker, voiced)
    assert (job.status, render.status, render.object_key) == (Status.FAILED, Status.FAILED, None)
    assert "Voice missing" in titles(render)
    assert not [key for key in store.objects if key.startswith("renders/")]


async def test_the_same_composition_is_reused_not_rendered_again(
    sessionmaker: async_sessionmaker[AsyncSession],
    redis: Redis,
    services: Services,
    voiced: Video,
    renderer: FakeRenderer,
    db: psycopg.Connection,
) -> None:
    plan_every_scene(db, voiced)

    await run(sessionmaker, redis, services, voiced, JobKind.RENDER)
    await run(sessionmaker, redis, services, voiced, JobKind.RENDER)

    first, second = await renders(sessionmaker, voiced)
    assert renderer.renders == 1
    assert (second.status, second.stop_reason, second.object_key) == (
        Status.DONE,
        "reused",
        first.object_key,
    )
    assert titles(second) == ["Voice synced", "Reused a render"]
