"""The render stage: are the visual plans and clips ready, and is the latest render current?

A render is current while hash(composition) of the scenes as they are now matches the one it
was made from. The API composes in memory (no audio is downloaded: clips are named by their
content-hashed media key), so any edit to a scene, its plan, its clip or the render settings
makes the render stale.
"""

import uuid
from collections.abc import Sequence

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from api.db.models import Clip, Job, JobKind, Render, Scene, Source, StopReason, Video
from api.jobs import latest_video_job
from api.schemas.render import PlanState, RenderSettings
from api.schemas.voiceover import VoiceSettings
from api.status import Status
from api.voiceover import (
    is_busy,
    latest_clips,
    script_approved,
    stale,
    video_scenes,
    voice_settings,
)
from graph.schemas import SceneVisualPlan
from render.composition import Composition, VideoScene, compose, render_key
from render.hyperframes_backend import VERSION
from render.renderer import OutputSettings
from render.theme import BUILDING_SAAS
from voice.timestamps import WordTiming

MAX_TRIES = 3  # the render critic's cap
GOOD_CLIPS = {Status.DONE, Status.NEEDS_YOU}  # a clip worth a listen still renders


def render_settings(video: Video) -> RenderSettings:
    return RenderSettings.model_validate(video.render_settings)


def output_settings(settings: RenderSettings) -> OutputSettings:
    return OutputSettings(
        quality=settings.quality, fps=settings.fps, resolution=settings.resolution
    )


def scene_plan(scene: Scene) -> SceneVisualPlan | None:
    return SceneVisualPlan.model_validate(scene.visual_plan) if scene.visual_plan else None


def plan_state(scene: Scene) -> PlanState:
    if scene.visual_plan is None:
        return "missing"
    return "ready" if scene.visual_hash == scene.narration_hash else "stale"


def clip_audio(scene: Scene, clip: Clip | None, voice: VoiceSettings) -> tuple[str, float] | None:
    """The clip's media key and length, if it is good, current and stored."""
    if clip is None or clip.status not in GOOD_CLIPS or stale(scene, clip, voice) is not None:
        return None
    if clip.object_key is None or clip.duration is None:
        return None
    return clip.object_key, clip.duration


def clip_ready(scene: Scene, clip: Clip | None, voice: VoiceSettings) -> bool:
    return clip_audio(scene, clip, voice) is not None


async def latest_render(session: AsyncSession, video_id: uuid.UUID) -> Render | None:
    render: Render | None = await session.scalar(
        select(Render)
        .where(Render.video_id == video_id)
        .order_by(Render.created_at.desc())
        .limit(1)
    )
    return render


async def source_titles(session: AsyncSession, scenes: Sequence[Scene]) -> dict[str, str]:
    """Titles of the sources chart values come from, for the chart's source line."""
    ids = {
        bar.source_id
        for scene in scenes
        if (plan := scene_plan(scene)) and plan.design == "chart"
        for bar in plan.bars
    }
    if not ids:
        return {}
    rows = await session.execute(
        select(Source.id, Source.title).where(Source.id.in_([uuid.UUID(i) for i in ids]))
    )
    return {str(source_id): title for source_id, title in rows.all()}


def render_scenes(
    scenes: Sequence[Scene],
    clips: dict[uuid.UUID, Clip],
    voice: VoiceSettings,
    titles: dict[str, str],
) -> list[VideoScene] | None:
    """The scenes as the renderer takes them, or None while a plan or a clip isn't ready."""
    ready = []
    for scene in scenes:
        clip, plan = clips.get(scene.id), scene_plan(scene)
        audio = clip_audio(scene, clip, voice)
        if clip is None or audio is None or plan is None or plan_state(scene) != "ready":
            return None
        key, duration = audio
        ready.append(
            VideoScene(
                section=scene.section,
                headline=scene.on_screen_text,
                plan=plan,
                audio_key=key,
                clip_duration=duration,
                words=[WordTiming.model_validate(timing) for timing in clip.word_timings or []],
                sources=titles,
            )
        )
    return ready


def composition_of(scenes: list[VideoScene], voice: VoiceSettings) -> Composition:
    return compose(scenes, BUILDING_SAAS, gap=voice.scene_gap_ms / 1000)


def composition_key(composition: Composition, settings: RenderSettings) -> str:
    """The render cache key for these scenes with these settings, on this backend version."""
    return render_key(composition, output_settings(settings), f"{settings.backend}@{VERSION}")


def current_key(composition: Composition | None, settings: RenderSettings) -> str | None:
    return composition_key(composition, settings) if composition else None


def blockers(
    scenes: Sequence[Scene], clips: dict[uuid.UUID, Clip], voice: VoiceSettings
) -> list[str]:
    reasons = []
    if not script_approved(scenes):
        return ["Approve the script first."]
    if missing := sum(not clip_ready(scene, clips.get(scene.id), voice) for scene in scenes):
        reasons.append(f"{missing} of {len(scenes)} voiceover clips aren't ready or up to date.")
    if unplanned := sum(plan_state(scene) != "ready" for scene in scenes):
        reasons.append(f"{unplanned} of {len(scenes)} scenes need a visual plan.")
    return reasons


def render_status(
    approved: bool,
    plan_job: Job | None,
    render_job: Job | None,
    render: Render | None,
    key: str | None,
    plans_ready: bool,
) -> Status:
    if not approved:
        return Status.NOT_STARTED
    if is_busy(plan_job) or is_busy(render_job):
        return Status.RUNNING
    if render is not None:
        if render.status == Status.FAILED:
            return Status.FAILED
        if key is not None and render.composition_hash == key:
            return render.status  # done, or needs_you when the critic flagged something
        return Status.NEEDS_YOU  # something changed since: re-render
    if plan_job is not None and plan_job.stop_reason == StopReason.ERROR:
        return Status.FAILED
    return Status.NEEDS_YOU if plans_ready else Status.NOT_STARTED


async def render_stage(session: AsyncSession, video: Video) -> Status:
    """Where the video's render is, for its stage tabs and the topic page."""
    scenes = await video_scenes(session, video.id)
    clips = await latest_clips(session, scenes)
    voice = voice_settings(video)
    ready = render_scenes(scenes, clips, voice, await source_titles(session, scenes))
    composition = composition_of(ready, voice) if ready else None
    return render_status(
        approved=script_approved(scenes),
        plan_job=await latest_video_job(session, video.id, JobKind.PLAN_VISUALS),
        render_job=await latest_video_job(session, video.id, JobKind.RENDER),
        render=await latest_render(session, video.id),
        key=current_key(composition, render_settings(video)),
        plans_ready=all(plan_state(scene) == "ready" for scene in scenes),
    )
