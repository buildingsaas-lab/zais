"""The voiceover stage: which clips still match their scenes, and where the stage is.

A clip matches its scene while it was made from the scene's narration (same `narration_hash`)
with the video's voice and speed (same `cache_key`). Editing one scene's narration makes only
that scene's clip stale; changing the voice or speed makes every clip stale.
"""

import uuid
from collections.abc import Sequence

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from api.db.models import Clip, Job, JobKind, Scene, StopReason, Video
from api.jobs import latest_video_job
from api.schemas.voiceover import Stale, VoiceSettings
from api.status import Status
from voice.tts import clip_cache_key


async def video_scenes(session: AsyncSession, video_id: uuid.UUID) -> list[Scene]:
    scenes = await session.scalars(
        select(Scene).where(Scene.video_id == video_id).order_by(Scene.position)
    )
    return list(scenes)


async def latest_clips(session: AsyncSession, scenes: Sequence[Scene]) -> dict[uuid.UUID, Clip]:
    """Each scene's newest clip. Older clips stay: they are the cache for audio made before."""
    clips = await session.scalars(
        select(Clip)
        .where(Clip.scene_id.in_([scene.id for scene in scenes]))
        .order_by(Clip.created_at)
    )
    return {clip.scene_id: clip for clip in clips}  # newest last, so it wins


def voice_settings(video: Video) -> VoiceSettings:
    return VoiceSettings.model_validate(video.voice_settings)


def clip_key(scene: Scene, settings: VoiceSettings) -> str:
    return clip_cache_key(scene.narration, settings.provider, settings.voice, settings.speed)


def stale(scene: Scene, clip: Clip, settings: VoiceSettings) -> Stale | None:
    if clip.narration_hash != scene.narration_hash:
        return "script_changed"
    if clip.cache_key != clip_key(scene, settings):
        return "voice_changed"
    return None


def needs_making(scene: Scene, clip: Clip | None, settings: VoiceSettings) -> bool:
    return clip is None or clip.status == Status.FAILED or stale(scene, clip, settings) is not None


def script_approved(scenes: Sequence[Scene]) -> bool:
    """Approving a script marks its scenes done (workers/jobs/write_script.py)."""
    return bool(scenes) and all(scene.status == Status.DONE for scene in scenes)


def is_busy(job: Job | None) -> bool:
    """Queued or running: a second voiceover job would only repeat it."""
    return job is not None and job.status in {Status.NOT_STARTED, Status.RUNNING}


def voice_status(
    job: Job | None,
    scenes: Sequence[Scene],
    clips: dict[uuid.UUID, Clip],
    settings: VoiceSettings,
) -> Status:
    if not script_approved(scenes):
        return Status.NOT_STARTED
    if is_busy(job):
        return Status.RUNNING
    made = [clips.get(scene.id) for scene in scenes]
    if not any(made):
        failed = job is not None and job.stop_reason == StopReason.ERROR
        return Status.FAILED if failed else Status.NOT_STARTED
    if any(clip and clip.status == Status.FAILED for clip in made):
        return Status.FAILED
    if all(
        clip and clip.status == Status.DONE and not stale(scene, clip, settings)
        for scene, clip in zip(scenes, made, strict=True)
    ):
        return Status.DONE
    return Status.NEEDS_YOU  # a clip is missing, stale or worth a listen


async def voice_stage(session: AsyncSession, video: Video) -> Status:
    """Where the video's voiceover is, for its stage tabs and the topic page."""
    scenes = await video_scenes(session, video.id)
    job = await latest_video_job(session, video.id, JobKind.VOICEOVER)
    clips = await latest_clips(session, scenes)
    return voice_status(job, scenes, clips, voice_settings(video))
