import uuid

from fastapi import APIRouter, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from api.db.models import JobKind, Topic
from api.deps import RedisClient, Session
from api.jobs import latest_job, start_job
from api.schemas.topics import TopicCreate, TopicDetail, TopicSummary

router = APIRouter(prefix="/topics", tags=["topics"])


@router.get("")
async def list_topics(session: Session) -> list[TopicSummary]:
    topics = await session.scalars(select(Topic).order_by(Topic.created_at.desc()))
    return [TopicSummary.model_validate(topic) for topic in topics]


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
    return TopicDetail.model_validate(topic).model_copy(
        update={"analysis_job_id": analysis.id if analysis else None}
    )
