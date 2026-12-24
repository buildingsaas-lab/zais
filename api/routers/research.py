import uuid

from fastapi import APIRouter, HTTPException, status
from sqlalchemy import select

from api.db.models import Fact, Source, Topic, TopicSource
from api.deps import Session
from api.schemas.research import ResearchFact, ResearchPack, ResearchSource

router = APIRouter(prefix="/topics", tags=["research"])


@router.get("/{topic_id}/research", responses={404: {"description": "Topic not found"}})
async def get_research(topic_id: uuid.UUID, session: Session) -> ResearchPack:
    """The topic's research pack: every source read, and every fact with its check verdict."""
    topic = await session.get(Topic, topic_id)
    if topic is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Topic not found")
    sources = await session.scalars(
        select(Source)
        .join(TopicSource, TopicSource.source_id == Source.id)
        .where(TopicSource.topic_id == topic_id)
        .order_by(Source.kind, Source.title)
    )
    facts = await session.scalars(
        select(Fact).where(Fact.topic_id == topic_id).order_by(Fact.position)
    )
    return ResearchPack(
        topic_id=topic.id,
        fact_check_note=topic.fact_check_note,
        sources=[ResearchSource.model_validate(source) for source in sources],
        facts=[ResearchFact.model_validate(fact) for fact in facts],
    )
