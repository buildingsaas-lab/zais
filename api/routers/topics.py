import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from api.db.models import Topic
from api.db.session import get_session
from api.schemas.topics import TopicCreate, TopicDetail, TopicSummary

router = APIRouter(prefix="/topics", tags=["topics"])

Session = Annotated[AsyncSession, Depends(get_session)]


@router.get("")
async def list_topics(session: Session) -> list[TopicSummary]:
    topics = await session.scalars(select(Topic).order_by(Topic.created_at.desc()))
    return [TopicSummary.model_validate(topic) for topic in topics]


@router.post("", status_code=status.HTTP_201_CREATED)
async def create_topic(body: TopicCreate, session: Session) -> TopicDetail:
    topic = Topic(title=body.title, brief=body.brief, videos=[])
    session.add(topic)
    await session.commit()
    return TopicDetail.model_validate(topic)


@router.get("/{topic_id}", responses={404: {"description": "Topic not found"}})
async def get_topic(topic_id: uuid.UUID, session: Session) -> TopicDetail:
    topic = await session.scalar(
        select(Topic).where(Topic.id == topic_id).options(selectinload(Topic.videos))
    )
    if topic is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Topic not found")
    return TopicDetail.model_validate(topic)
