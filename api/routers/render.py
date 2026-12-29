"""A video's render: each scene written (write_scenes job), then the MP4 (render job)."""

import uuid

from fastapi import APIRouter, HTTPException, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from api.config import Settings
from api.db.models import Clip, JobKind, Logo, Render, RenderBackend, Scene, Video
from api.deps import Media, RedisClient, Session
from api.jobs import latest_video_job, start_job
from api.logos import (
    all_logos,
    chosen_logo,
    logo_box,
    logo_out,
    shown_logo,
    video_logo,
)
from api.render import (
    MAX_TRIES,
    blockers,
    clip_ready,
    composition_of,
    current_key,
    frame_of,
    latest_render,
    render_scenes,
    render_settings,
    render_status,
    scene_keys,
    still_keys,
    to_write,
    visual_state,
    write_budget,
)
from api.routers.videos import NOT_FOUND, get_video_or_404
from api.schemas.jobs import JobSummary
from api.schemas.render import (
    CriticEntry,
    RenderOut,
    RenderScene,
    RenderSettings,
    RenderView,
    RewriteScene,
)
from api.schemas.voiceover import VoiceSettings
from api.status import Status
from api.storage import MediaStore
from api.voiceover import is_busy, latest_clips, script_approved, video_scenes, voice_settings
from render.timing import ScenePlacement, place_scenes
from voice.timestamps import WordTiming

router = APIRouter(prefix="/videos", tags=["render"])


@router.get("/{video_id}/render", responses=NOT_FOUND)
async def get_render(
    video_id: uuid.UUID, request: Request, session: Session, media: Media
) -> RenderView:
    video = await get_video_or_404(session, video_id)
    return await render_view(session, video, media, request.app.state.settings)


@router.post("/{video_id}/scenes/write", status_code=status.HTTP_202_ACCEPTED, responses=NOT_FOUND)
async def write_scenes(
    video_id: uuid.UUID, request: Request, session: Session, redis: RedisClient, media: Media
) -> RenderView:
    """Write the scenes whose file is missing or stale. Scenes that still match are kept."""
    video = await get_video_or_404(session, video_id)
    settings: Settings = request.app.state.settings
    view = await render_view(session, video, media, settings)
    await _can_write(session, video, view)
    if view.to_write == 0:
        raise HTTPException(status.HTTP_409_CONFLICT, detail="Every scene is written and current")
    await _start_writing(session, redis, video, view.to_write, rewrite=[])
    return await render_view(session, video, media, settings)


@router.post(
    "/{video_id}/scenes/{scene_id}/rewrite",
    status_code=status.HTTP_202_ACCEPTED,
    responses=NOT_FOUND,
)
async def rewrite_scene(
    video_id: uuid.UUID,
    scene_id: uuid.UUID,
    body: RewriteScene,
    request: Request,
    session: Session,
    redis: RedisClient,
    media: Media,
) -> RenderView:
    """Write one scene again, as its note asks. The scene as it is stays until the new one is
    ready; other scenes that are missing or stale are written too."""
    video = await get_video_or_404(session, video_id)
    scene = await session.get(Scene, scene_id)
    if scene is None or scene.video_id != video.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Scene not found")
    settings: Settings = request.app.state.settings
    view = await render_view(session, video, media, settings)
    await _can_write(session, video, view)
    if not next(s.can_write for s in view.scenes if s.scene_id == scene.id):
        raise HTTPException(status.HTTP_409_CONFLICT, detail="This scene's voiceover isn't ready")
    scene.visual_note = body.note.strip()
    await session.commit()
    count = view.to_write + (1 if _is_ready(view, scene.id) else 0)
    await _start_writing(session, redis, video, count, rewrite=[str(scene.id)])
    return await render_view(session, video, media, settings)


@router.post("/{video_id}/render", status_code=status.HTTP_202_ACCEPTED, responses=NOT_FOUND)
async def make_render(
    video_id: uuid.UUID, request: Request, session: Session, redis: RedisClient, media: Media
) -> RenderView:
    """Render the video once every scene is written for its current clip."""
    video = await get_video_or_404(session, video_id)
    view = await render_view(session, video, media, request.app.state.settings)
    if view.blockers:
        raise HTTPException(status.HTTP_409_CONFLICT, detail=view.blockers[0])
    if is_busy(await latest_video_job(session, video.id, JobKind.WRITE_SCENES)):
        raise HTTPException(status.HTTP_409_CONFLICT, detail="Wait for the scenes to be written")
    if is_busy(await latest_video_job(session, video.id, JobKind.RENDER)):
        raise HTTPException(status.HTTP_409_CONFLICT, detail="The video is already rendering")
    if view.render and view.render.current and view.render.status != Status.FAILED:
        raise HTTPException(status.HTTP_409_CONFLICT, detail="This render is up to date")
    budget = request.app.state.settings.job_budget_usd
    await start_job(
        session, redis, JobKind.RENDER, budget, topic_id=video.topic_id, video_id=video.id
    )
    return await render_view(session, video, media, request.app.state.settings)


@router.put("/{video_id}/render/settings", responses=NOT_FOUND)
async def save_render_settings(
    video_id: uuid.UUID, body: RenderSettings, request: Request, session: Session, media: Media
) -> RenderView:
    """Save how the video renders. Any change makes the last render stale."""
    video = await get_video_or_404(session, video_id)
    if body.backend != RenderBackend.HYPERFRAMES:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, detail="The Remotion backend isn't set up yet"
        )
    if isinstance(body.logo, uuid.UUID) and await session.get(Logo, body.logo) is None:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, detail="That logo is gone")
    video.render_settings = body.model_dump(mode="json")
    await session.commit()
    return await render_view(session, video, media, request.app.state.settings)


async def _can_write(session: AsyncSession, video: Video, view: RenderView) -> None:
    if not view.script_approved:
        raise HTTPException(status.HTTP_409_CONFLICT, detail="Approve the script first")
    if is_busy(await latest_video_job(session, video.id, JobKind.WRITE_SCENES)):
        raise HTTPException(status.HTTP_409_CONFLICT, detail="The scenes are already being written")
    if is_busy(await latest_video_job(session, video.id, JobKind.RENDER)):
        raise HTTPException(status.HTTP_409_CONFLICT, detail="Wait for the render to finish")


def _is_ready(view: RenderView, scene_id: uuid.UUID) -> bool:
    return any(s.scene_id == scene_id and s.visual_state == "ready" for s in view.scenes)


async def _start_writing(
    session: AsyncSession, redis: RedisClient, video: Video, count: int, rewrite: list[str]
) -> None:
    """Queue a write_scenes job, budgeted for `count` scenes at API prices (its fallback)."""
    await start_job(
        session,
        redis,
        JobKind.WRITE_SCENES,
        write_budget(count),
        topic_id=video.topic_id,
        video_id=video.id,
        params={"rewrite": rewrite},
    )


def scene_writers(settings: Settings) -> list[str]:
    return [name for name in (settings.model_visuals, settings.model_visuals_fallback) if name]


async def render_view(
    session: AsyncSession, video: Video, media: MediaStore, settings: Settings
) -> RenderView:
    scenes = await video_scenes(session, video.id)
    clips = await latest_clips(session, scenes)
    voice, render_config = voice_settings(video), render_settings(video)
    ready = render_scenes(scenes, clips, voice)
    frame = frame_of(video)
    logo = await chosen_logo(session, render_config)
    in_video = video_logo(logo, render_config.logo_size)
    key = current_key(
        composition_of(ready, voice, frame, in_video) if ready else None, render_config, frame
    )
    scene_job = await latest_video_job(session, video.id, JobKind.WRITE_SCENES)
    render_job = await latest_video_job(session, video.id, JobKind.RENDER)
    render = await latest_render(session, video.id)
    starts = _starts(scenes, clips, voice.scene_gap_ms / 1000) if ready else {}
    reasons = blockers(scenes, clips, voice)
    approved = script_approved(scenes)
    keys = scene_keys(scenes, clips, voice)
    writing = len(to_write(scenes, clips, voice))
    return RenderView(
        video_id=video.id,
        status=render_status(
            approved=approved,
            scene_job=scene_job,
            render_job=render_job,
            render=render,
            key=key,
            scenes_ready=ready is not None,
        ),
        script_approved=approved,
        scene_job=JobSummary.model_validate(scene_job) if scene_job else None,
        render_job=JobSummary.model_validate(render_job) if render_job else None,
        settings=render_config,
        logo=shown_logo(logo),
        logo_box=logo_box(frame, render_config.logo_size),
        logos=[logo_out(each, media) for each in await all_logos(session)],
        scenes=[
            render_scene(scene, clips.get(scene.id), voice, keys[scene.id], starts, media)
            for scene in scenes
        ],
        render=render_out(render, key, media) if render else None,
        to_write=writing,
        writers=scene_writers(settings),
        write_budget_usd=write_budget(writing),
        can_render=not reasons and not is_busy(render_job) and not is_busy(scene_job),
        blockers=reasons,
    )


def _starts(
    scenes: list[Scene], clips: dict[uuid.UUID, Clip], gap: float
) -> dict[uuid.UUID, ScenePlacement]:
    """Each scene's place in the video, as compose lays them out."""
    durations = [clips[scene.id].duration or 0.0 for scene in scenes]
    placements, _ = place_scenes(durations, gap)
    return dict(zip([scene.id for scene in scenes], placements, strict=True))


def render_scene(
    scene: Scene,
    clip: Clip | None,
    voice: VoiceSettings,
    key: str | None,
    starts: dict[uuid.UUID, ScenePlacement],
    media: MediaStore,
) -> RenderScene:
    place = starts.get(scene.id)
    return RenderScene(
        scene_id=scene.id,
        position=scene.position,
        section=scene.section,
        title=scene.title,
        headline=scene.on_screen_text,
        narration=scene.narration,
        suggested=scene.visual.value,
        visual_state=visual_state(scene, key),
        writer=scene.visual_writer,
        summary=scene.visual_summary,
        note=scene.visual_note,
        stills=[media.link(still) for still in still_keys(scene.visual_html)],
        can_write=clip_ready(scene, clip, voice),
        start=place.start if place else None,
        voice_start=place.voice_start if place else None,
        duration=place.length if place else None,
        words=[WordTiming.model_validate(t) for t in (clip.word_timings if clip else None) or []],
    )


def render_out(render: Render, key: str | None, media: MediaStore) -> RenderOut:
    return RenderOut(
        id=render.id,
        status=render.status,
        attempt=render.attempt,
        max_attempts=MAX_TRIES,
        video_url=media.link(render.object_key) if render.object_key else None,
        critic_log=[CriticEntry.model_validate(entry) for entry in render.critic_log],
        stop_reason=render.stop_reason,
        created_at=render.created_at,
        current=key is not None and render.composition_hash == key,
    )
