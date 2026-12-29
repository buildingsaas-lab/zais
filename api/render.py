"""The render stage: are the scenes written and the clips ready, and is the latest render current?

A scene is written for its narration, its clip and where its voice starts (its key, below): a new
narration or clip makes it stale until it is written again. A render is current while
hash(composition) of the scenes as they are now matches the one it was made from. The API
composes in memory (no audio or logo is downloaded: both are named by their content-hashed media
key), so any edit to a scene, its clip, the logo or the render settings makes the render stale.
"""

import hashlib
import uuid
from collections.abc import Sequence

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from api.db.models import Clip, Job, JobKind, Render, Scene, StopReason, Video
from api.jobs import latest_video_job
from api.logos import chosen_logo, video_logo
from api.schemas.render import RenderSettings, VisualState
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
from render.composition import Composition, VideoScene, compose, render_key
from render.frame import Frame, frame_for
from render.hyperframes_backend import VERSION
from render.logo import VideoLogo
from render.renderer import OutputSettings
from render.theme import BUILDING_SAAS
from render.timing import LEAD_IN
from render.writer import STILLS_AT
from voice.timestamps import WordTiming

MAX_TRIES = 3  # the render critic's cap
GOOD_CLIPS = {Status.DONE, Status.NEEDS_YOU}  # a clip worth a listen still renders
# What one scene costs when the API writes it (a write and a fix), from the M8 test: the
# budget a write_scenes job gets is this per scene, plus room. Claude Code on a plan costs $0.
API_SCENE_USD = 0.40
BUDGET_ROOM = 1.5


def render_settings(video: Video) -> RenderSettings:
    return RenderSettings.model_validate(video.render_settings)


def frame_of(video: Video) -> Frame:
    """A short is 9:16; a long video, 16:9."""
    return frame_for(video.format.value)


def output_settings(settings: RenderSettings, frame: Frame) -> OutputSettings:
    return OutputSettings(
        quality=settings.quality,
        fps=settings.fps,
        resolution=settings.resolution,
        orientation=frame.orientation,
    )


def clip_audio(scene: Scene, clip: Clip | None, voice: VoiceSettings) -> tuple[str, float] | None:
    """The clip's media key and length, if it is good, current and stored."""
    if clip is None or clip.status not in GOOD_CLIPS or stale(scene, clip, voice) is not None:
        return None
    if clip.object_key is None or clip.duration is None:
        return None
    return clip.object_key, clip.duration


def clip_ready(scene: Scene, clip: Clip | None, voice: VoiceSettings) -> bool:
    return clip_audio(scene, clip, voice) is not None


def scene_key(scene: Scene, clip_key: str, first: bool) -> str:
    """What a scene is written for: its narration, its clip (by content) and where its voice
    starts in the scene (scene 1 has a lead-in). The gap after it may change freely."""
    offset = LEAD_IN if first else 0.0
    return hashlib.sha256(f"{scene.narration_hash}\n{clip_key}\n{offset:.3f}".encode()).hexdigest()


def scene_keys(
    scenes: Sequence[Scene], clips: dict[uuid.UUID, Clip], voice: VoiceSettings
) -> dict[uuid.UUID, str | None]:
    """Each scene's key, or None while its clip isn't ready (it can't be written yet)."""
    keys: dict[uuid.UUID, str | None] = {}
    for number, scene in enumerate(scenes):
        audio = clip_audio(scene, clips.get(scene.id), voice)
        keys[scene.id] = scene_key(scene, audio[0], number == 0) if audio else None
    return keys


def visual_state(scene: Scene, key: str | None) -> VisualState:
    if scene.visual_html is None:
        return "missing"
    return "ready" if key is not None and scene.visual_key == key else "stale"


def to_write(
    scenes: Sequence[Scene], clips: dict[uuid.UUID, Clip], voice: VoiceSettings
) -> list[Scene]:
    """Scenes whose clip is ready and whose file is missing or stale."""
    keys = scene_keys(scenes, clips, voice)
    return [s for s in scenes if keys[s.id] and visual_state(s, keys[s.id]) != "ready"]


def write_budget(count: int) -> float:
    """A write_scenes job's budget: the API price of `count` scenes, with room."""
    return round(count * API_SCENE_USD * BUDGET_ROOM, 2)


def still_keys(html: str | None) -> list[str]:
    """Where a written scene's stills are stored: named by its file's content."""
    if html is None:
        return []
    digest = hashlib.sha256(html.encode()).hexdigest()[:24]
    return [f"scenes/{digest}/still-{number}.jpg" for number in range(len(STILLS_AT))]


async def latest_render(session: AsyncSession, video_id: uuid.UUID) -> Render | None:
    render: Render | None = await session.scalar(
        select(Render)
        .where(Render.video_id == video_id)
        .order_by(Render.created_at.desc())
        .limit(1)
    )
    return render


def render_scenes(
    scenes: Sequence[Scene], clips: dict[uuid.UUID, Clip], voice: VoiceSettings
) -> list[VideoScene] | None:
    """The scenes as the renderer takes them, or None while a scene or a clip isn't ready."""
    keys = scene_keys(scenes, clips, voice)
    ready = []
    for scene in scenes:
        clip = clips.get(scene.id)
        audio = clip_audio(scene, clip, voice)
        if clip is None or audio is None or scene.visual_html is None:
            return None
        if visual_state(scene, keys[scene.id]) != "ready":
            return None
        key, duration = audio
        ready.append(
            VideoScene(
                section=scene.section,
                headline=scene.on_screen_text,
                html=scene.visual_html,
                audio_key=key,
                clip_duration=duration,
                words=[WordTiming.model_validate(timing) for timing in clip.word_timings or []],
            )
        )
    return ready


def composition_of(
    scenes: list[VideoScene], voice: VoiceSettings, frame: Frame, logo: VideoLogo | None
) -> Composition:
    return compose(scenes, BUILDING_SAAS, gap=voice.scene_gap_ms / 1000, frame=frame, logo=logo)


def composition_key(composition: Composition, settings: RenderSettings, frame: Frame) -> str:
    """The render cache key for these scenes with these settings, on this backend version."""
    output = output_settings(settings, frame)
    return render_key(composition, output, f"{settings.backend}@{VERSION}")


def current_key(
    composition: Composition | None, settings: RenderSettings, frame: Frame
) -> str | None:
    return composition_key(composition, settings, frame) if composition else None


def blockers(
    scenes: Sequence[Scene], clips: dict[uuid.UUID, Clip], voice: VoiceSettings
) -> list[str]:
    reasons = []
    if not script_approved(scenes):
        return ["Approve the script first."]
    if missing := sum(not clip_ready(scene, clips.get(scene.id), voice) for scene in scenes):
        reasons.append(f"{missing} of {len(scenes)} voiceover clips aren't ready or up to date.")
    keys = scene_keys(scenes, clips, voice)
    if unwritten := sum(visual_state(scene, keys[scene.id]) != "ready" for scene in scenes):
        reasons.append(f"{unwritten} of {len(scenes)} scenes need writing.")
    return reasons


def render_status(
    approved: bool,
    scene_job: Job | None,
    render_job: Job | None,
    render: Render | None,
    key: str | None,
    scenes_ready: bool,
) -> Status:
    if not approved:
        return Status.NOT_STARTED
    if is_busy(scene_job) or is_busy(render_job):
        return Status.RUNNING
    if render is not None:
        if render.status == Status.FAILED:
            return Status.FAILED
        if key is not None and render.composition_hash == key:
            return render.status  # done, or needs_you when the critic flagged something
        return Status.NEEDS_YOU  # something changed since: re-render
    if scene_job is not None and scene_job.stop_reason == StopReason.ERROR:
        return Status.FAILED
    return Status.NEEDS_YOU if scenes_ready else Status.NOT_STARTED


async def render_stage(session: AsyncSession, video: Video) -> Status:
    """Where the video's render is, for its stage tabs and the topic page."""
    scenes = await video_scenes(session, video.id)
    clips = await latest_clips(session, scenes)
    voice = voice_settings(video)
    ready = render_scenes(scenes, clips, voice)
    frame, settings = frame_of(video), render_settings(video)
    logo = video_logo(await chosen_logo(session, settings), settings.logo_size)
    composition = composition_of(ready, voice, frame, logo) if ready else None
    return render_status(
        approved=script_approved(scenes),
        scene_job=await latest_video_job(session, video.id, JobKind.WRITE_SCENES),
        render_job=await latest_video_job(session, video.id, JobKind.RENDER),
        render=await latest_render(session, video.id),
        key=current_key(composition, settings, frame),
        scenes_ready=ready is not None,
    )
