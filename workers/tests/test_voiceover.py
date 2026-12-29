"""The voiceover job: a clip per scene, and only changed scenes are spoken again."""

import hashlib
from collections.abc import AsyncIterator
from pathlib import Path

import psycopg
import pytest
from redis.asyncio import Redis
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from api.db.models import Clip, Job, JobKind, Scene, Topic, Video, VoiceProvider
from api.jobs import start_job
from api.status import Status
from graph.tests.fakes import ScriptedModels
from render.tests.fakes import FakeRenderer
from research.tests.fakes import FakeResearch
from voice.tests.fakes import FakeVoice
from workers import events, runner
from workers.context import Services
from workers.queue import connect_redis
from workers.tests.fakes import MemoryStore

pytestmark = [pytest.mark.db, pytest.mark.redis, pytest.mark.anyio]

NARRATIONS = [
    "A graph can stop and wait for you.",
    "It saves its state in Postgres first.",
    "Then your answer picks it up again.",
]


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture
async def redis(redis_url: str) -> AsyncIterator[Redis]:
    client = connect_redis(redis_url)
    yield client
    await client.aclose()


@pytest.fixture
def voice() -> FakeVoice:
    return FakeVoice()


@pytest.fixture
def store() -> MemoryStore:
    return MemoryStore()


@pytest.fixture
def services(voice: FakeVoice, store: MemoryStore, tmp_path: Path) -> Services:
    return Services(
        checkpointer=None,  # type: ignore[arg-type]  # the voiceover runs no graph
        models=ScriptedModels([]),
        research=FakeResearch(),
        media=store,
        voices={VoiceProvider.KOKORO: voice},
        transcriber=voice,
        renderer=FakeRenderer(),
        work_dir=tmp_path,
    )


def narration_hash(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


@pytest.fixture
async def video(sessionmaker: async_sessionmaker[AsyncSession], db: psycopg.Connection) -> Video:
    """A video whose script of 3 scenes is approved."""
    async with sessionmaker() as session:
        video = Video(topic=Topic(title="Human review in LangGraph"), title="Pausing a graph")
        session.add(video)
        await session.flush()
        session.add_all(
            Scene(
                video_id=video.id,
                position=position,
                title=f"Scene {position}",
                narration=text,
                narration_hash=narration_hash(text),
                status=Status.DONE,
            )
            for position, text in enumerate(NARRATIONS, start=1)
        )
        await session.commit()
        return video


async def no_wait(_seconds: float) -> None:
    pass


async def voiceover(
    sessionmaker: async_sessionmaker[AsyncSession],
    redis: Redis,
    services: Services,
    video: Video,
) -> Job:
    async with sessionmaker() as session:
        job = await start_job(
            session, redis, JobKind.VOICEOVER, 1.0, video.topic_id, video_id=video.id
        )
    await runner.run_job(job.id, sessionmaker, redis, no_wait, services)
    async with sessionmaker() as session:
        found = await session.get(Job, job.id)
        assert found is not None
        return found


async def clips(sessionmaker: async_sessionmaker[AsyncSession], video: Video) -> list[Clip]:
    """Every clip of the video, oldest first."""
    async with sessionmaker() as session:
        found = await session.scalars(
            select(Clip)
            .join(Scene)
            .where(Scene.video_id == video.id)
            .order_by(Clip.created_at, Scene.position)
        )
        return list(found)


def edit(db: psycopg.Connection, video: Video, position: int, text: str) -> None:
    db.execute(
        "UPDATE scenes SET narration = %s, narration_hash = %s "
        "WHERE video_id = %s AND position = %s",
        (text, narration_hash(text), video.id, position),
    )


async def test_every_scene_gets_a_clip_with_its_words_timed(
    sessionmaker: async_sessionmaker[AsyncSession],
    redis: Redis,
    services: Services,
    video: Video,
    voice: FakeVoice,
    store: MemoryStore,
) -> None:
    job = await voiceover(sessionmaker, redis, services, video)

    assert (job.status, job.progress) == (Status.DONE, 1)
    made = await clips(sessionmaker, video)
    assert [clip.status for clip in made] == [Status.DONE] * 3
    assert voice.spoken == NARRATIONS
    first = made[0]
    assert first.object_key == f"clips/{first.cache_key}.wav"
    assert store.objects[first.object_key][1] == "audio/wav"
    assert [timing["word"] for timing in first.word_timings or []] == NARRATIONS[0].split()
    assert {timing["source"] for timing in first.word_timings or []} == {"heard"}
    assert first.duration and first.duration > 0
    logged = [r.event for r in await events.history(redis, job.id) if r.event.type == "log"]
    assert [(event.title, event.status) for event in logged][0] == ("Scene 1 · Scene 1", "done")
    assert voice.unloaded == 2  # as engine and as transcriber, once the job ends


async def test_a_second_run_keeps_every_clip(
    sessionmaker: async_sessionmaker[AsyncSession],
    redis: Redis,
    services: Services,
    video: Video,
    voice: FakeVoice,
) -> None:
    await voiceover(sessionmaker, redis, services, video)
    job = await voiceover(sessionmaker, redis, services, video)

    assert job.status == Status.DONE
    assert len(voice.spoken) == 3  # nothing spoken the second time
    assert len(await clips(sessionmaker, video)) == 3


async def test_an_edited_scene_is_the_only_one_spoken_again(
    sessionmaker: async_sessionmaker[AsyncSession],
    redis: Redis,
    services: Services,
    video: Video,
    voice: FakeVoice,
    db: psycopg.Connection,
) -> None:
    await voiceover(sessionmaker, redis, services, video)
    edit(db, video, 2, "It saves its state in a checkpoint first.")

    await voiceover(sessionmaker, redis, services, video)

    assert voice.spoken[3:] == ["It saves its state in a checkpoint first."]
    newest = (await clips(sessionmaker, video))[-1]
    assert newest.narration_hash == narration_hash("It saves its state in a checkpoint first.")


async def test_a_new_speed_speaks_every_scene_and_going_back_reuses_the_audio(
    sessionmaker: async_sessionmaker[AsyncSession],
    redis: Redis,
    services: Services,
    video: Video,
    voice: FakeVoice,
    db: psycopg.Connection,
) -> None:
    await voiceover(sessionmaker, redis, services, video)
    db.execute("UPDATE videos SET voice_settings = %s WHERE id = %s", ('{"speed": 1.1}', video.id))
    await voiceover(sessionmaker, redis, services, video)
    assert len(voice.spoken) == 6

    db.execute("UPDATE videos SET voice_settings = '{}' WHERE id = %s", (video.id,))
    job = await voiceover(sessionmaker, redis, services, video)

    assert job.status == Status.DONE
    assert len(voice.spoken) == 6  # 1.0x audio was made before: reused, not spoken
    made = await clips(sessionmaker, video)
    assert [clip.speed for clip in made[-3:]] == [1.0, 1.0, 1.0]
    assert made[-1].object_key == made[2].object_key


async def test_a_scene_that_fails_fails_alone(
    sessionmaker: async_sessionmaker[AsyncSession],
    redis: Redis,
    services: Services,
    video: Video,
    voice: FakeVoice,
) -> None:
    voice.fail_on = "Postgres"

    job = await voiceover(sessionmaker, redis, services, video)

    assert job.status == Status.FAILED
    assert job.error == "1 of 3 clips failed; see the scenes marked failed"
    made = await clips(sessionmaker, video)
    assert [(clip.status, clip.error) for clip in made] == [
        (Status.DONE, None),
        (Status.FAILED, "The engine broke"),
        (Status.DONE, None),
    ]

    voice.fail_on = None
    job = await voiceover(sessionmaker, redis, services, video)

    assert job.status == Status.DONE
    assert voice.spoken[2:] == [NARRATIONS[1]]  # only the failed scene again


async def test_a_clip_whisper_barely_hears_is_flagged_to_listen_to(
    sessionmaker: async_sessionmaker[AsyncSession],
    redis: Redis,
    services: Services,
    video: Video,
    voice: FakeVoice,
) -> None:
    voice.mishear = {"graph": "giraffe", "can": "cannot", "stop": "shop", "wait": "weight"}

    job = await voiceover(sessionmaker, redis, services, video)

    assert job.status == Status.DONE
    first = (await clips(sessionmaker, video))[0]
    assert first.status == Status.NEEDS_YOU
    assert first.error == "Whisper heard only 50% of the words: listen to this clip"
    assert [t["source"] for t in first.word_timings or []][1:3] == ["tts", "tts"]


async def test_an_unapproved_script_is_not_voiced(
    sessionmaker: async_sessionmaker[AsyncSession],
    redis: Redis,
    services: Services,
    video: Video,
    voice: FakeVoice,
    db: psycopg.Connection,
) -> None:
    db.execute("UPDATE scenes SET status = 'needs_you' WHERE video_id = %s", (video.id,))

    job = await voiceover(sessionmaker, redis, services, video)

    assert (job.status, job.error) == (
        Status.FAILED,
        "Approve the script before making the voiceover",
    )
    assert voice.spoken == []
