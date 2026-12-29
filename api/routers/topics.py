import uuid

from fastapi import APIRouter, HTTPException, Request, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from api.db.models import Fact, JobKind, Topic, TopicSource, Verdict, Video
from api.deps import RedisClient, Session
from api.jobs import latest_job, latest_video_job, script_status, start_job
from api.render import render_stage
from api.schemas.research import ResearchSummary
from api.schemas.topics import TopicCreate, TopicDetail, TopicSummary
from api.voiceover import voice_stage

router = APIRouter(prefix="/topics", tags=["topics"])


@router.get("")
async def list_topics(session: Session) -> list[TopicSummary]:
    video_count = (
        select(func.count())
        .where(Video.topic_id == Topic.id, Video.parent_id.is_(None))
        .scalar_subquery()
    )
    rows = await session.execute(select(Topic, video_count).order_by(Topic.created_at.desc()))
    return [
        TopicSummary.model_validate(topic).model_copy(update={"video_count": count})
        for topic, count in rows
    ]


@router.post("", status_code=status.HTTP_201_CREATED)
async def create_topic(
    body: TopicCreate, request: Request, session: Session, redis: RedisClient
) -> TopicDetail:
    """Save the topic and start analysing it; follow along with `analysis_job_id`."""
    topic = Topic(
        title=body.title,
        brief=body.brief,
        audience=body.audience,
        target_minutes=body.target_minutes,
        shorts_only=body.shorts_only,
        videos=[],
    )
    session.add(topic)
    await session.commit()
    budget = body.budget_usd or request.app.state.settings.job_budget_usd
    job = await start_job(session, redis, JobKind.ANALYZE_TOPIC, budget, topic_id=topic.id)
    return TopicDetail.model_validate(topic).model_copy(update={"analysis_job_id": job.id})


@router.get("/{topic_id}", responses={404: {"description": "Topic not found"}})
async def get_topic(topic_id: uuid.UUID, session: Session) -> TopicDetail:
    topic = await session.scalar(
        select(Topic).where(Topic.id == topic_id).options(selectinload(Topic.videos))
    )
    if topic is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Topic not found")
    analysis = await latest_job(session, topic.id, JobKind.ANALYZE_TOPIC)
    detail = TopicDetail.model_validate(topic)
    rows = {video.id: video for video in topic.videos}
    for video in detail.videos:
        job = await latest_video_job(session, video.id, JobKind.WRITE_SCRIPT)
        video.script_status = script_status(job)
        video.voice_status = await voice_stage(session, rows[video.id])
        video.render_status = await render_stage(session, rows[video.id])
    # A short made from a long video is listed under it, not as an episode.
    top = [video for video in detail.videos if rows[video.id].parent_id is None]
    for video in top:
        video.shorts = [s for s in detail.videos if rows[s.id].parent_id == video.id]
    return detail.model_copy(
        update={
            "videos": top,
            "analysis_job_id": analysis.id if analysis else None,
            "research": await research_summary(session, topic.id),
        }
    )


async def research_summary(session: AsyncSession, topic_id: uuid.UUID) -> ResearchSummary:
    flagged = Fact.verdict != Verdict.SUPPORTED
    facts, flagged_facts = (
        await session.execute(
            select(func.count(), func.count().filter(flagged)).where(Fact.topic_id == topic_id)
        )
    ).one()
    sources = await session.scalar(
        select(func.count()).select_from(TopicSource).where(TopicSource.topic_id == topic_id)
    )
    return ResearchSummary(facts=facts, sources=sources or 0, flagged=flagged_facts)
