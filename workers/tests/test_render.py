"""After the voiceover: writing each scene's file, then rendering with the critic loop."""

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
    Logo,
    Render,
    Scene,
    SceneVisual,
    Topic,
    Video,
    VoiceProvider,
)
from api.jobs import start_job
from api.render import render_stage, still_keys
from api.schemas.jobs import LogEvent, RenderAttemptEvent
from api.status import Status
from graph.tests.fakes import ScriptedModels
from render.renderer import CheckReport, Finding
from render.tests.fakes import FakeRenderer
from render.tests.samples import written_scene
from render.tests.scripted_writer import ScriptedWriter
from render.title_card import WRITER as TITLE_CARD
from render.writer import WriterUnavailable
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
SCENE = written_scene("{id}")  # what the scripted writers write, as each scene's id
BROKEN = SCENE.replace("tl.to(", "Math.random(); tl.to(", 1)  # fails the scene contract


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
def claude_code() -> ScriptedWriter:
    return ScriptedWriter("claude-code:claude-opus-5-5", default=SCENE)


@pytest.fixture
def api_writer() -> ScriptedWriter:
    return ScriptedWriter("anthropic:claude-opus-5-5", default=SCENE)


@pytest.fixture
def services(
    models: ScriptedModels,
    renderer: FakeRenderer,
    store: MemoryStore,
    tmp_path: Path,
    claude_code: ScriptedWriter,
    api_writer: ScriptedWriter,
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
        scene_writers=[claude_code, api_writer],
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


@pytest.fixture
async def written(
    sessionmaker: async_sessionmaker[AsyncSession],
    redis: Redis,
    services: Services,
    voiced: Video,
    claude_code: ScriptedWriter,
) -> Video:
    """The video once every scene is written (the writer's calls are then forgotten)."""
    job = await run(sessionmaker, redis, services, voiced, JobKind.WRITE_SCENES)
    assert job.status == Status.DONE
    claude_code.calls.clear()
    return voiced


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


async def logs(redis: Redis, job: Job) -> list[LogEvent]:
    return [e for r in await events.history(redis, job.id) if isinstance(e := r.event, LogEvent)]


async def test_claude_code_writes_every_scene_with_its_stills(
    sessionmaker: async_sessionmaker[AsyncSession],
    redis: Redis,
    services: Services,
    voiced: Video,
    claude_code: ScriptedWriter,
    store: MemoryStore,
) -> None:
    assert await stage(sessionmaker, voiced) == Status.NOT_STARTED, "nothing starts on its own"

    job = await run(sessionmaker, redis, services, voiced, JobKind.WRITE_SCENES)

    first, second = await scenes(sessionmaker, voiced)
    assert job.status == Status.DONE and job.progress == 1
    assert sorted(call[0] for call in claude_code.calls) == ["s01", "s02"]
    assert second.visual_html == SCENE.replace("{id}", "s02")
    assert (second.visual_writer, second.visual_summary) == (
        "claude-code:claude-opus-5-5",
        "Scene s02 as scripted.",
    )
    assert first.visual_key and second.visual_key and first.visual_key != second.visual_key
    assert job.input_tokens == 2000 and job.cost_usd == 0, "on the plan, priced at $0"
    for scene in (first, second):
        assert all(store.objects[key][1] == "image/jpeg" for key in still_keys(scene.visual_html))
    details = [log.detail for log in await logs(redis, job) if log.title.startswith("Scene")]
    assert all("$0.50 at API prices, on your plan" in (detail or "") for detail in details)
    assert await stage(sessionmaker, voiced) == Status.NEEDS_YOU  # ready to render


async def test_the_api_writes_when_claude_code_is_out_of_usage(
    sessionmaker: async_sessionmaker[AsyncSession],
    redis: Redis,
    services: Services,
    voiced: Video,
    claude_code: ScriptedWriter,
    api_writer: ScriptedWriter,
) -> None:
    claude_code.replies = [WriterUnavailable("Claude Code is out of plan usage")]

    job = await run(sessionmaker, redis, services, voiced, JobKind.WRITE_SCENES)

    assert len(claude_code.calls) == 1, "asked once, then skipped for the rest of the job"
    assert all(
        s.visual_writer == "anthropic:claude-opus-5-5" for s in await scenes(sessionmaker, voiced)
    )
    assert job.cost_usd == pytest.approx(2 * (1000 * 4 + 500 * 20) / 1_000_000)


async def test_a_writer_that_is_not_signed_in_is_skipped(
    sessionmaker: async_sessionmaker[AsyncSession],
    redis: Redis,
    services: Services,
    voiced: Video,
    claude_code: ScriptedWriter,
) -> None:
    claude_code.missing = "Claude Code isn't signed in"

    job = await run(sessionmaker, redis, services, voiced, JobKind.WRITE_SCENES)

    assert claude_code.calls == []
    assert "Claude Code (claude-opus-5-5) skipped" in [log.title for log in await logs(redis, job)]


async def test_check_errors_go_back_once_then_the_scene_keeps_its_title_card(
    sessionmaker: async_sessionmaker[AsyncSession],
    redis: Redis,
    services: Services,
    voiced: Video,
    claude_code: ScriptedWriter,
    api_writer: ScriptedWriter,
) -> None:
    claude_code.default = BROKEN
    api_writer.missing = "ANTHROPIC_API_KEY isn't set"

    job = await run(sessionmaker, redis, services, voiced, JobKind.WRITE_SCENES)

    first, _ = await scenes(sessionmaker, voiced)
    s01 = [change for sid, change in claude_code.calls if sid == "s01"]
    assert s01[0] == [] and any("Math.random" in error for error in s01[1])
    assert len(s01) == 2, "one fix round"
    assert first.visual_writer == TITLE_CARD and "s01-title" in (first.visual_html or "")
    scene_logs = [log for log in await logs(redis, job) if log.title.startswith("Scene")]
    assert all(log.status == Status.NEEDS_YOU for log in scene_logs)
    assert await stage(sessionmaker, voiced) == Status.NEEDS_YOU, "title cards still render"


async def test_writing_again_keeps_current_scenes(
    sessionmaker: async_sessionmaker[AsyncSession],
    redis: Redis,
    services: Services,
    written: Video,
    claude_code: ScriptedWriter,
    db: psycopg.Connection,
) -> None:
    edited = "It saves its state in Postgres, then it waits."
    db.execute(
        "UPDATE scenes SET narration = %s, narration_hash = %s "
        "WHERE video_id = %s AND position = 2",
        (edited, hashlib.sha256(edited.encode()).hexdigest(), written.id),
    )
    # The edit makes scene 2's clip stale too: the voiceover runs again first.
    await run(sessionmaker, redis, services, written, JobKind.VOICEOVER)

    await run(sessionmaker, redis, services, written, JobKind.WRITE_SCENES)

    assert [sid for sid, _ in claude_code.calls] == ["s02"]


async def test_a_rewrite_changes_the_scene_as_its_note_asks(
    sessionmaker: async_sessionmaker[AsyncSession],
    redis: Redis,
    services: Services,
    written: Video,
    claude_code: ScriptedWriter,
) -> None:
    first, _ = await scenes(sessionmaker, written)
    async with sessionmaker() as session:
        scene = await session.get(Scene, first.id)
        assert scene is not None
        scene.visual_note = "Make the code bigger."
        await session.commit()
        await start_job(
            session,
            redis,
            JobKind.WRITE_SCENES,
            1.0,
            written.topic_id,
            params={"rewrite": [str(first.id)]},
            video_id=written.id,
        )

    job = await run(sessionmaker, redis, services, written, JobKind.WRITE_SCENES)

    assert claude_code.calls == [("s01", ["The creator asks: Make the code bigger."])]
    assert job.params == {"rewrite": []}, "a resumed job won't rewrite it again"


async def test_a_render_that_passes_its_checks_is_stored(
    sessionmaker: async_sessionmaker[AsyncSession],
    redis: Redis,
    services: Services,
    written: Video,
    models: ScriptedModels,
    store: MemoryStore,
) -> None:
    job = await run(sessionmaker, redis, services, written, JobKind.RENDER)

    (render,) = await renders(sessionmaker, written)
    assert job.status == Status.DONE and job.progress == 1
    assert (render.status, render.attempt, render.stop_reason) == (
        Status.DONE,
        1,
        "passed on try 1",
    )
    assert render.object_key == f"renders/{render.composition_hash}.mp4"
    assert store.objects[render.object_key][1] == "video/mp4"
    assert titles(render) == ["Voice synced", "Try 1 rendering", "Try 1 passed"]
    assert await stage(sessionmaker, written) == Status.DONE
    assert models.unloaded >= 1, "the LLM is unloaded before media work"


async def test_a_scene_that_fails_the_check_goes_back_to_its_writer(
    sessionmaker: async_sessionmaker[AsyncSession],
    redis: Redis,
    services: Services,
    written: Video,
    renderer: FakeRenderer,
    claude_code: ScriptedWriter,
) -> None:
    renderer.reports = [error_in("s02")]
    claude_code.replies = [SCENE.replace("approve", "accept")]

    job = await run(sessionmaker, redis, services, written, JobKind.RENDER)

    (render,) = await renders(sessionmaker, written)
    _, second = await scenes(sessionmaker, written)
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
    assert claude_code.calls == [("s02", ["text_overflow: Text escapes its box"])]
    assert "accept" in (second.visual_html or "")
    assert titles(render)[1] == "Try 1 failed the check"
    assert await stage(sessionmaker, written) == Status.DONE, "the fix is the scene now"


async def test_the_critic_stops_on_an_error_it_cannot_fix(
    sessionmaker: async_sessionmaker[AsyncSession],
    redis: Redis,
    services: Services,
    written: Video,
    renderer: FakeRenderer,
) -> None:
    renderer.reports = [error_in(None)]

    job = await run(sessionmaker, redis, services, written, JobKind.RENDER)

    (render,) = await renders(sessionmaker, written)
    assert (job.status, render.status, renderer.renders) == (Status.FAILED, Status.FAILED, 0)
    assert "can't fix" in (render.stop_reason or "") and job.error == render.stop_reason
    assert await stage(sessionmaker, written) == Status.FAILED


async def test_the_critic_stops_after_three_tries(
    sessionmaker: async_sessionmaker[AsyncSession],
    redis: Redis,
    services: Services,
    written: Video,
    renderer: FakeRenderer,
    claude_code: ScriptedWriter,
) -> None:
    renderer.reports = [error_in("s01")] * 3

    await run(sessionmaker, redis, services, written, JobKind.RENDER)

    (render,) = await renders(sessionmaker, written)
    assert (render.status, render.attempt, renderer.renders) == (Status.FAILED, 3, 0)
    assert (render.stop_reason or "").startswith("Stopped after 3 tries: text_overflow")
    assert len(claude_code.calls) == 2  # fixed twice; no fix after the last try


async def test_a_video_that_fails_its_file_checks_is_not_stored(
    sessionmaker: async_sessionmaker[AsyncSession],
    redis: Redis,
    services: Services,
    written: Video,
    renderer: FakeRenderer,
    store: MemoryStore,
) -> None:
    renderer.silent = True

    job = await run(sessionmaker, redis, services, written, JobKind.RENDER)

    (render,) = await renders(sessionmaker, written)
    assert (job.status, render.status, render.object_key) == (Status.FAILED, Status.FAILED, None)
    assert "Voice missing" in titles(render)
    assert not [key for key in store.objects if key.startswith("renders/")]


async def test_the_same_composition_is_reused_not_rendered_again(
    sessionmaker: async_sessionmaker[AsyncSession],
    redis: Redis,
    services: Services,
    written: Video,
    renderer: FakeRenderer,
) -> None:
    await run(sessionmaker, redis, services, written, JobKind.RENDER)
    await run(sessionmaker, redis, services, written, JobKind.RENDER)

    first, second = await renders(sessionmaker, written)
    assert renderer.renders == 1
    assert (second.status, second.stop_reason, second.object_key) == (
        Status.DONE,
        "reused",
        first.object_key,
    )
    assert titles(second) == ["Voice synced", "Reused a render"]


async def test_a_new_default_logo_makes_the_render_stale_and_the_next_one_shows_it(
    sessionmaker: async_sessionmaker[AsyncSession],
    redis: Redis,
    services: Services,
    written: Video,
    renderer: FakeRenderer,
    store: MemoryStore,
) -> None:
    await run(sessionmaker, redis, services, written, JobKind.RENDER)
    assert 'src="assets/brand/logo.png"' in renderer.checked[-1]  # the brand's mark
    await store.put("logos/abc.webp", b"RIFF....WEBP", "image/webp")
    async with sessionmaker() as session:
        session.add(
            Logo(
                name="Wordmark",
                file_hash="abc",
                object_key="logos/abc.webp",
                content_type="image/webp",
                is_default=True,
            )
        )
        await session.commit()

    stale = await stage(sessionmaker, written)
    job = await run(sessionmaker, redis, services, written, JobKind.RENDER)

    first, second = await renders(sessionmaker, written)
    assert stale == Status.NEEDS_YOU
    assert (job.status, renderer.renders) == (Status.DONE, 2)
    assert second.composition_hash != first.composition_hash
    assert 'src="assets/brand/logo.webp"' in renderer.checked[-1]
    assert "width: 280px; height: 72px;" in renderer.checked[-1]
    assert await stage(sessionmaker, written) == Status.DONE


async def test_a_logo_whose_file_is_gone_is_skipped_and_the_video_still_renders(
    sessionmaker: async_sessionmaker[AsyncSession],
    redis: Redis,
    services: Services,
    written: Video,
    renderer: FakeRenderer,
) -> None:
    async with sessionmaker() as session:
        session.add(
            Logo(
                name="Wordmark",
                file_hash="gone",
                object_key="logos/gone.png",  # not in the media store
                content_type="image/png",
                is_default=True,
            )
        )
        await session.commit()

    job = await run(sessionmaker, redis, services, written, JobKind.RENDER)

    (render,) = await renders(sessionmaker, written)
    assert (job.status, render.status, render.stop_reason) == (
        Status.DONE,
        Status.DONE,
        "passed on try 1",
    )
    assert titles(render) == ["Voice synced", "Logo skipped", "Try 1 rendering", "Try 1 passed"]
    assert "logos/gone.png" in render.critic_log[1]["detail"]
    assert 'id="logo"' not in renderer.checked[-1]
    assert await stage(sessionmaker, written) == Status.NEEDS_YOU  # out of date: no logo in it
