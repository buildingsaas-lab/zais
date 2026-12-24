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
