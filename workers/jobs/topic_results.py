"""Saving what the topic graph found: the decision, the research pack, and the planned videos
(long videos, or a shorts-only topic's stand-alone shorts)."""

import uuid

from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from api.db.models import Fact, SourceKind, Topic, TopicFormat, Verdict, Video, VideoFormat
from graph.nodes.write_script import SHORT_SECTION
from graph.schemas import ShortIdea
from graph.state import TopicState


async def save_results(session: AsyncSession, topic: Topic, values: TopicState) -> None:
    decision = values["decision"]
    topic.format = TopicFormat(decision.format)
    topic.decision = decision.model_dump(mode="json")
    topic.fact_check_note = values.get("fact_check_note")
    await _replace_facts(session, topic, values)
    await _add_planned_videos(session, topic, values)
    await session.commit()


async def _replace_facts(session: AsyncSession, topic: Topic, values: TopicState) -> None:
    """The latest analysis replaces the topic's facts. A fact's source is the one it was last
    checked against (round 2 may have found a better one)."""
    await session.execute(delete(Fact).where(Fact.topic_id == topic.id))
    pairs = zip(values.get("facts", []), values.get("checks", []), strict=True)
    for position, (fact, check) in enumerate(pairs, start=1):
        source_id = check.source_id or fact.source_id
        session.add(
            Fact(
                topic_id=topic.id,
                position=position,
                kind=SourceKind(fact.kind),
                question=fact.question,
                claim=fact.claim,
                source_id=uuid.UUID(source_id) if source_id else None,
                verdict=Verdict(check.verdict),
                verdict_reason=check.reason,
                check_round=check.round,
            )
        )


async def _add_planned_videos(session: AsyncSession, topic: Topic, values: TopicState) -> None:
    """Creates the planned videos, unless the topic has videos already (never overwrite work)."""
    if "episodes" not in values and "short_ideas" not in values:
        return
    existing = await session.scalar(select(func.count()).where(Video.topic_id == topic.id))
    if existing:
        return
    for episode, idea in enumerate(values.get("short_ideas", []), start=1):
        session.add(stand_alone_short(topic, episode, idea))
    episodes = values["episodes"].videos if "episodes" in values else []
    for episode, planned in enumerate(episodes, start=1):
        session.add(
            Video(
                topic_id=topic.id,
                episode=episode,
                title=planned.title,
                plan={"outcomes": planned.outcomes, "outline": planned.outline},
            )
        )


def stand_alone_short(topic: Topic, episode: int, idea: ShortIdea) -> Video:
    """A shorts-only topic's short: 9:16, no long video behind it, written from the facts."""
    return Video(
        topic_id=topic.id,
        episode=episode,
        format=VideoFormat.SHORT,
        title=idea.title,
        plan={
            "outcomes": [idea.idea],
            "outline": [SHORT_SECTION],
            "short": idea.model_dump(mode="json"),
        },
    )
