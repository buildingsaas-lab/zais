"""A video's render: visual plans per scene (plan_visuals job), then the MP4 (render job)."""

import uuid

from fastapi import APIRouter, HTTPException, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from api.db.models import Clip, JobKind, Render, RenderBackend, Scene, Video
from api.deps import Media, RedisClient, Session
from api.jobs import latest_video_job, start_job
from api.render import (
    MAX_TRIES,
    blockers,
    composition_of,
    current_key,
    latest_render,
    plan_state,
    render_scenes,
    render_settings,
    render_status,
    scene_plan,
    source_titles,
)
from api.routers.videos import NOT_FOUND, get_video_or_404
from api.schemas.jobs import JobSummary
from api.schemas.render import CriticEntry, RenderOut, RenderScene, RenderSettings, RenderView
from api.status import Status
from api.storage import MediaStore
from api.voiceover import is_busy, latest_clips, script_approved, video_scenes, voice_settings
from graph.nodes.plan_visuals import plan_problems
from graph.schemas import SceneClaim, SceneVisualPlan
from render.timing import ScenePlacement, place_scenes
from voice.timestamps import WordTiming

router = APIRouter(prefix="/videos", tags=["render"])


@router.get("/{video_id}/render", responses=NOT_FOUND)
async def get_render(video_id: uuid.UUID, session: Session, media: Media) -> RenderView:
    video = await get_video_or_404(session, video_id)
    return await render_view(session, video, media)


@router.post("/{video_id}/visuals", status_code=status.HTTP_202_ACCEPTED, responses=NOT_FOUND)
async def plan_visuals(
    video_id: uuid.UUID, request: Request, session: Session, redis: RedisClient, media: Media
) -> RenderView:
    """Plan the scenes whose plan is missing or stale. Plans that still match are kept."""
    video = await get_video_or_404(session, video_id)
    view = await render_view(session, video, media)
    if not view.script_approved:
        raise HTTPException(status.HTTP_409_CONFLICT, detail="Approve the script first")
    if is_busy(await latest_video_job(session, video.id, JobKind.PLAN_VISUALS)):
        raise HTTPException(status.HTTP_409_CONFLICT, detail="The scenes are already being planned")
    if view.to_plan == 0:
        raise HTTPException(status.HTTP_409_CONFLICT, detail="Every scene has a current plan")
    await _start(request, session, redis, video, JobKind.PLAN_VISUALS)
    return await render_view(session, video, media)


@router.put("/{video_id}/scenes/{scene_id}/visual", responses=NOT_FOUND)
async def save_scene_visual(
    video_id: uuid.UUID, scene_id: uuid.UUID, body: SceneVisualPlan, session: Session, media: Media
) -> RenderView:
    """Save a reviewed plan: edited code, labels or points, or another design. The same rules as
    the planner's apply, so what is saved fits the frame."""
    video = await get_video_or_404(session, video_id)
    scene = await session.get(Scene, scene_id)
    if scene is None or scene.video_id != video.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Scene not found")
    claims = [SceneClaim.model_validate(claim) for claim in scene.claims]
    if problem := plan_problems(body, scene.on_screen_text, claims):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, detail=problem)
    scene.visual_plan = body.model_dump(mode="json")
    scene.visual_hash = scene.narration_hash  # reviewed against the narration as it is now
    await session.commit()
    return await render_view(session, video, media)


@router.post("/{video_id}/render", status_code=status.HTTP_202_ACCEPTED, responses=NOT_FOUND)
async def make_render(
    video_id: uuid.UUID, request: Request, session: Session, redis: RedisClient, media: Media
) -> RenderView:
    """Render the video once every scene has a current plan and clip."""
    video = await get_video_or_404(session, video_id)
    view = await render_view(session, video, media)
    if view.blockers:
        raise HTTPException(status.HTTP_409_CONFLICT, detail=view.blockers[0])
    if is_busy(await latest_video_job(session, video.id, JobKind.PLAN_VISUALS)):
        raise HTTPException(status.HTTP_409_CONFLICT, detail="Wait for the plans to finish")
    if is_busy(await latest_video_job(session, video.id, JobKind.RENDER)):
        raise HTTPException(status.HTTP_409_CONFLICT, detail="The video is already rendering")
    if view.render and view.render.current and view.render.status != Status.FAILED:
        raise HTTPException(status.HTTP_409_CONFLICT, detail="This render is up to date")
    await _start(request, session, redis, video, JobKind.RENDER)
    return await render_view(session, video, media)


@router.put("/{video_id}/render/settings", responses=NOT_FOUND)
async def save_render_settings(
    video_id: uuid.UUID, body: RenderSettings, session: Session, media: Media
) -> RenderView:
    """Save how the video renders. Any change makes the last render stale."""
    video = await get_video_or_404(session, video_id)
    if body.backend != RenderBackend.HYPERFRAMES:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, detail="The Remotion backend isn't set up yet"
        )
    video.render_settings = body.model_dump(mode="json")
    await session.commit()
    return await render_view(session, video, media)


async def _start(
    request: Request, session: AsyncSession, redis: RedisClient, video: Video, kind: JobKind
) -> None:
    budget = request.app.state.settings.job_budget_usd
    await start_job(session, redis, kind, budget, topic_id=video.topic_id, video_id=video.id)


async def render_view(session: AsyncSession, video: Video, media: MediaStore) -> RenderView:
    scenes = await video_scenes(session, video.id)
    clips = await latest_clips(session, scenes)
    voice, settings = voice_settings(video), render_settings(video)
    ready = render_scenes(scenes, clips, voice, await source_titles(session, scenes))
    key = current_key(composition_of(ready, voice) if ready else None, settings)
    plan_job = await latest_video_job(session, video.id, JobKind.PLAN_VISUALS)
    render_job = await latest_video_job(session, video.id, JobKind.RENDER)
    render = await latest_render(session, video.id)
    starts = _starts(scenes, clips, voice.scene_gap_ms / 1000) if ready else {}
    reasons = blockers(scenes, clips, voice)
    approved = script_approved(scenes)
    return RenderView(
        video_id=video.id,
        status=render_status(
            approved=approved,
            plan_job=plan_job,
            render_job=render_job,
            render=render,
            key=key,
            plans_ready=all(plan_state(scene) == "ready" for scene in scenes),
        ),
        script_approved=approved,
        plan_job=JobSummary.model_validate(plan_job) if plan_job else None,
        render_job=JobSummary.model_validate(render_job) if render_job else None,
        settings=settings,
        scenes=[render_scene(scene, clips.get(scene.id), starts) for scene in scenes],
        render=render_out(render, key, media) if render else None,
        to_plan=sum(plan_state(scene) != "ready" for scene in scenes),
        can_render=not reasons and not is_busy(render_job) and not is_busy(plan_job),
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
    scene: Scene, clip: Clip | None, starts: dict[uuid.UUID, ScenePlacement]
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
        plan=scene_plan(scene),
        plan_state=plan_state(scene),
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
