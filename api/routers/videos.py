import hashlib
import uuid
from typing import Any

from fastapi import APIRouter, HTTPException, Request, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from api.db.models import Job, JobKind, Scene, Source, Topic, Video, VideoFormat
from api.deps import RedisClient, Session
from api.jobs import (
    answer_review,
    is_waiting_for_review,
    latest_video_job,
    script_status,
    start_job,
)
from api.render import render_stage
from api.schemas.jobs import JobSummary
from api.schemas.topics import VideoPlan
from api.schemas.videos import (
    ClaimOut,
    ReviewAnswer,
    SceneEdit,
    SceneOut,
    ScriptView,
    ShortMoment,
    VideoDetail,
    VideoRef,
    VideoStages,
    WriteScript,
)
from api.status import Status
from api.voiceover import voice_stage
from graph.nodes.review_script import MAX_REVISIONS

router = APIRouter(prefix="/videos", tags=["videos"])
NOT_FOUND: dict[int | str, dict[str, Any]] = {404: {"description": "Video not found"}}


async def get_video_or_404(session: AsyncSession, video_id: uuid.UUID) -> Video:
    video = await session.get(Video, video_id)
    if video is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Video not found")
    return video


@router.get("/{video_id}", responses=NOT_FOUND)
async def get_video(video_id: uuid.UUID, session: Session) -> VideoDetail:
    video = await get_video_or_404(session, video_id)
    topic = await session.get(Topic, video.topic_id)
    assert topic is not None
    job = await latest_video_job(session, video.id, JobKind.WRITE_SCRIPT)
    parent = await session.get(Video, video.parent_id) if video.parent_id else None
    shorts = await session.scalars(
        select(Video).where(Video.parent_id == video.id).order_by(Video.episode)
    )
    moment = (video.plan or {}).get("short")
    return VideoDetail(
        id=video.id,
        topic_id=topic.id,
        topic_title=topic.title,
        topic_format=topic.format,
        episode=video.episode,
        title=video.title,
        plan=VideoPlan.model_validate(video.plan) if video.plan else None,
        stages=VideoStages(
            script=script_status(job),
            voice=await voice_stage(session, video),
            render=await render_stage(session, video),
        ),
        format=video.format,
        parent=_ref(parent) if parent else None,
        short=ShortMoment.model_validate(moment) if moment else None,
        shorts=[_ref(short) for short in shorts],
    )


def _ref(video: Video) -> VideoRef:
    return VideoRef(id=video.id, episode=video.episode, title=video.title)


@router.get("/{video_id}/script", responses=NOT_FOUND)
async def get_script(video_id: uuid.UUID, session: Session) -> ScriptView:
    video = await get_video_or_404(session, video_id)
    return await script_view(session, video)


@router.post("/{video_id}/script", status_code=status.HTTP_202_ACCEPTED, responses=NOT_FOUND)
async def write_script(
    video_id: uuid.UUID,
    request: Request,
    session: Session,
    redis: RedisClient,
    body: WriteScript | None = None,
) -> ScriptView:
    """Start writing the script; it pauses for your review when written. With `shorts`, up to 3
    moments of the first draft are picked for 9:16 shorts, each written as its own script."""
    video = await get_video_or_404(session, video_id)
    if not video.plan:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, detail="This video has no episode plan"
        )
    shorts = bool(body and body.shorts)
    if shorts and video.format == VideoFormat.SHORT:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, detail="A short can't have shorts of its own"
        )
    if shorts and await session.scalar(select(func.count()).where(Video.parent_id == video.id)):
        raise HTTPException(status.HTTP_409_CONFLICT, detail="This video has its shorts already")
    latest = await latest_video_job(session, video.id, JobKind.WRITE_SCRIPT)
    if latest and latest.status != Status.FAILED:
        raise HTTPException(status.HTTP_409_CONFLICT, detail="This video already has a script")
    budget = request.app.state.settings.job_budget_usd
    await start_job(
        session,
        redis,
        JobKind.WRITE_SCRIPT,
        budget,
        topic_id=video.topic_id,
        video_id=video.id,
        params={"shorts": True} if shorts else None,
    )
    return await script_view(session, video)


@router.patch("/{video_id}/scenes/{scene_id}", responses=NOT_FOUND)
async def edit_scene(
    video_id: uuid.UUID, scene_id: uuid.UUID, body: SceneEdit, session: Session
) -> SceneOut:
    """Save an edit while the script waits for review, or once it's approved. A new narration
    gets a new hash, so only this scene's voiceover clip and render go stale."""
    scene = await session.get(Scene, scene_id)
    if scene is None or scene.video_id != video_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Scene not found")
    if not is_editable(await latest_video_job(session, video_id, JobKind.WRITE_SCRIPT)):
        raise HTTPException(status.HTTP_409_CONFLICT, detail="The script isn't open for edits")
    if body.narration is not None and body.narration != scene.narration:
        scene.narration = body.narration
        scene.narration_hash = hashlib.sha256(body.narration.encode()).hexdigest()
    if body.on_screen_text is not None:
        scene.on_screen_text = body.on_screen_text
    if body.visual is not None:
        scene.visual = body.visual
    await session.commit()
    return (await scenes_out(session, [scene]))[0]


@router.post("/{video_id}/script/review", responses=NOT_FOUND)
async def review_script(
    video_id: uuid.UUID, body: ReviewAnswer, session: Session, redis: RedisClient
) -> JobSummary:
    """Approve the script, or ask for changes (with a note). The script job carries on."""
    await get_video_or_404(session, video_id)
    if body.action == "revise" and not body.note:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, detail="Say what to change")
    job = await latest_video_job(session, video_id, JobKind.WRITE_SCRIPT)
    if job is None:
        raise HTTPException(status.HTTP_409_CONFLICT, detail="Nothing is waiting for review")
    await answer_review(session, redis, job, body.action, body.note, MAX_REVISIONS)
    return JobSummary.model_validate(job)


def is_editable(job: Job | None) -> bool:
    """Edits save while the script waits for review and after it's approved, not while the
    script is being written."""
    return is_waiting_for_review(job) or (job is not None and job.status == Status.DONE)


async def script_view(session: AsyncSession, video: Video) -> ScriptView:
    job = await latest_video_job(session, video.id, JobKind.WRITE_SCRIPT)
    scenes = await session.scalars(
        select(Scene).where(Scene.video_id == video.id).order_by(Scene.position)
    )
    revisions = job.params.get("revisions", 0) if job else 0
    return ScriptView(
        video_id=video.id,
        status=script_status(job),
        job=JobSummary.model_validate(job) if job else None,
        scenes=await scenes_out(session, list(scenes)),
        can_edit=is_editable(job),
        in_review=is_waiting_for_review(job),
        revisions_left=max(0, MAX_REVISIONS - revisions),
        review_note=(job.params.get("review_note") or None) if job else None,
    )


async def scenes_out(session: AsyncSession, scenes: list[Scene]) -> list[SceneOut]:
    """Scenes with each claim's source title and link."""
    ids = {uuid.UUID(claim["source_id"]) for scene in scenes for claim in scene.claims}
    sources = {
        source.id: source
        for source in await session.scalars(select(Source).where(Source.id.in_(ids)))
    }
    return [
        SceneOut(
            id=scene.id,
            position=scene.position,
            section=scene.section,
            title=scene.title,
            narration=scene.narration,
            on_screen_text=scene.on_screen_text,
            visual=scene.visual,
            claims=[
                ClaimOut(
                    text=claim["text"],
                    source_id=source.id,
                    source_title=source.title,
                    source_url=source.url,
                )
                for claim in scene.claims
                if (source := sources.get(uuid.UUID(claim["source_id"])))
            ],
            flagged_sentences=list(scene.flagged_sentences),
        )
        for scene in scenes
    ]
