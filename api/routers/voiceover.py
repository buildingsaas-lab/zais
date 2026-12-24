"""A video's voiceover: a clip per scene, made by the voiceover job (workers/jobs/voiceover.py)."""

import uuid

from fastapi import APIRouter, HTTPException, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from api.db.models import Clip, JobKind, Scene, Video, VoiceProvider
from api.deps import Media, RedisClient, Session
from api.jobs import latest_video_job, start_job
from api.routers.videos import NOT_FOUND, get_video_or_404
from api.schemas.jobs import JobSummary
from api.schemas.voiceover import ClipOut, VoiceoverView, VoiceScene, VoiceSettings
from api.status import Status
from api.storage import MediaStore
from api.voiceover import (
    is_busy,
    latest_clips,
    needs_making,
    script_approved,
    stale,
    video_scenes,
    voice_settings,
    voice_status,
)
from voice.timestamps import WordTiming, script_words

router = APIRouter(prefix="/videos", tags=["voiceover"])


@router.get("/{video_id}/voiceover", responses=NOT_FOUND)
async def get_voiceover(video_id: uuid.UUID, session: Session, media: Media) -> VoiceoverView:
    video = await get_video_or_404(session, video_id)
    return await voiceover_view(session, video, media)


@router.post("/{video_id}/voiceover", status_code=status.HTTP_202_ACCEPTED, responses=NOT_FOUND)
async def make_voiceover(
    video_id: uuid.UUID, request: Request, session: Session, redis: RedisClient, media: Media
) -> VoiceoverView:
    """Make the clips that are missing, stale or failed. Clips that still match are kept."""
    video = await get_video_or_404(session, video_id)
    view = await voiceover_view(session, video, media)
    if not view.script_approved:
        raise HTTPException(status.HTTP_409_CONFLICT, detail="Approve the script first")
    if is_busy(await latest_video_job(session, video.id, JobKind.VOICEOVER)):
        raise HTTPException(status.HTTP_409_CONFLICT, detail="The voiceover is already being made")
    if view.to_make == 0:
        raise HTTPException(status.HTTP_409_CONFLICT, detail="Every clip is up to date")
    budget = request.app.state.settings.job_budget_usd
    await start_job(
        session, redis, JobKind.VOICEOVER, budget, topic_id=video.topic_id, video_id=video.id
    )
    return await voiceover_view(session, video, media)


@router.put("/{video_id}/voiceover/settings", responses=NOT_FOUND)
async def save_voice_settings(
    video_id: uuid.UUID, body: VoiceSettings, session: Session, media: Media
) -> VoiceoverView:
    """Save how the narration is spoken. A new voice or speed makes every clip stale."""
    video = await get_video_or_404(session, video_id)
    if body.provider != VoiceProvider.KOKORO:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, detail="The Qwen voice clone isn't set up yet"
        )
    video.voice_settings = body.model_dump(mode="json")
    await session.commit()
    return await voiceover_view(session, video, media)


async def voiceover_view(session: AsyncSession, video: Video, media: MediaStore) -> VoiceoverView:
    scenes = await video_scenes(session, video.id)
    clips = await latest_clips(session, scenes)
    settings = voice_settings(video)
    job = await latest_video_job(session, video.id, JobKind.VOICEOVER)
    return VoiceoverView(
        video_id=video.id,
        status=voice_status(job, scenes, clips, settings),
        job=JobSummary.model_validate(job) if job else None,
        settings=settings,
        scenes=[voice_scene(scene, clips.get(scene.id), settings, media) for scene in scenes],
        script_approved=script_approved(scenes),
        to_make=sum(needs_making(scene, clips.get(scene.id), settings) for scene in scenes),
    )


def voice_scene(
    scene: Scene, clip: Clip | None, settings: VoiceSettings, media: MediaStore
) -> VoiceScene:
    return VoiceScene(
        scene_id=scene.id,
        position=scene.position,
        title=scene.title,
        word_count=len(script_words(scene.narration)),
        clip=clip_out(scene, clip, settings, media) if clip else None,
    )


def clip_out(scene: Scene, clip: Clip, settings: VoiceSettings, media: MediaStore) -> ClipOut:
    audio_url = None
    if clip.object_key and clip.status != Status.FAILED:
        audio_url = media.link(clip.object_key)
    return ClipOut(
        id=clip.id,
        status=clip.status,
        provider=clip.provider,
        voice=clip.voice,
        speed=clip.speed,
        duration=clip.duration,
        audio_url=audio_url,
        words=[WordTiming.model_validate(timing) for timing in clip.word_timings or []],
        problem=clip.error,
        stale=stale(scene, clip, settings),
    )
