"""API models for a topic's research pack: its sources and the checked facts taken from them."""

import uuid

from pydantic import BaseModel, ConfigDict

from api.db.models import SourceKind, Verdict


class ResearchSummary(BaseModel):
    """Counts for the topic page's research card."""

    facts: int
    sources: int
    # Facts the fact check didn't support (disputed or unsourced).
    flagged: int


class ResearchSource(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    kind: SourceKind
    title: str
    url: str


class ResearchFact(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    position: int
    kind: SourceKind
    question: str
    claim: str
    source_id: uuid.UUID | None
    verdict: Verdict
    verdict_reason: str
    check_round: int


class ResearchPack(BaseModel):
    topic_id: uuid.UUID
    # Why the fact check stopped; None until the research has run.
    fact_check_note: str | None
    sources: list[ResearchSource]
    facts: list[ResearchFact]
