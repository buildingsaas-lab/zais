"""Typed data the graph's nodes take and return. Every LLM answer is validated against one of these.

Changing a model here changes what the LLM is asked for: ask first (see CLAUDE.md).
"""

from typing import Literal

from pydantic import BaseModel, Field

# ── Inputs ───────────────────────────────────────────────────────────────────


class TopicInput(BaseModel):
    """What the person asked for, as the graph sees it."""

    topic_id: str
    title: str
    brief: str = ""
    audience: str
    target_minutes: int = Field(ge=5, le=120, description="Target length of one video")


# ── Topic analysis ───────────────────────────────────────────────────────────


class Breadth(BaseModel):
    label: Literal["Narrow", "Medium", "Wide"]
    score: float = Field(ge=0, le=1, description="0 = one narrow idea, 1 = a whole field")
    reason: str = Field(max_length=300)


class TopicAssessment(BaseModel):
    """The LLM's read of a topic. The single-or-series call is made from it in code (rubric.py)."""

    breadth: Breadth
    prerequisites: list[str] = Field(
        max_length=10, description="Concepts a viewer must already know, short names"
    )
    estimated_minutes: int = Field(
        ge=2, le=300, description="Minutes of video needed to teach the topic well"
    )
    outcomes: list[str] = Field(
        min_length=1, max_length=8, description="Distinct things a viewer can do afterwards"
    )
    summary: str = Field(max_length=400, description="One sentence: what the topic covers")


class DecisionSignal(BaseModel):
    """One rubric criterion: what it measured, and its 0-1 score."""

    name: str
    value: str
    score: float = Field(ge=0, le=1)


class TopicDecision(BaseModel):
    format: Literal["single", "series"]
    videos: int = Field(ge=1, le=6)
    reason: str
    total_score: float = Field(ge=0, le=1)
    signals: list[DecisionSignal]


# ── Spend ────────────────────────────────────────────────────────────────────


class TokenUsage(BaseModel):
    """Tokens one node used, by model; the worker prices it against the job's budget."""

    model: str
    input_tokens: int = 0
    output_tokens: int = 0


# ── Research ─────────────────────────────────────────────────────────────────

SourceKind = Literal["web", "docs", "github", "paper"]


class ResearchQuestion(BaseModel):
    """One question for one research worker; each kind of worker reads a different place."""

    kind: SourceKind
    question: str = Field(max_length=200, description="What this worker should find out")
    search_query: str = Field(max_length=120, description="Short search engine query")


class ResearchPlan(BaseModel):
    questions: list[ResearchQuestion] = Field(
        min_length=1, max_length=4, description="At most one question per kind"
    )


class ExtractedFact(BaseModel):
    claim: str = Field(max_length=300, description="One checkable statement, in plain words")
    source: int = Field(ge=0, description="The [S#] number it comes from; 0 if none")


class ExtractedFacts(BaseModel):
    """What the LLM pulled out of one worker's sources."""

    facts: list[ExtractedFact] = Field(max_length=8)


class ResearchFact(BaseModel):
    """A fact in the research pack. `source_id` is a `sources` row; None means unsourced."""

    kind: SourceKind
    question: str
    claim: str
    source_id: str | None


# ── Fact check ───────────────────────────────────────────────────────────────

Verdict = Literal["supported", "disputed", "unsourced"]


class ClaimVerdict(BaseModel):
    fact: int = Field(ge=1, description="The [F#] number of the fact")
    verdict: Verdict
    reason: str = Field(max_length=300)


class ClaimVerdicts(BaseModel):
    """The LLM's verdicts on one batch of facts."""

    verdicts: list[ClaimVerdict]


class FactCheck(BaseModel):
    """The verdict on one fact, in the same order as the facts. `source_id` is the source it was
    checked against, which round 2 may have replaced."""

    verdict: Verdict
    reason: str
    source_id: str | None
    round: int = Field(ge=1, le=2)


# ── Episode plan ─────────────────────────────────────────────────────────────


class PlannedVideo(BaseModel):
    title: str = Field(max_length=90)
    outcomes: list[str] = Field(
        min_length=1, max_length=5, description="What a viewer can do after this video"
    )
    outline: list[str] = Field(
        min_length=3, max_length=10, description="Section headings, in order"
    )


class EpisodePlan(BaseModel):
    videos: list[PlannedVideo] = Field(min_length=1, max_length=6)
