"""The topic graph's state, and the dependencies its nodes get at run time.

List fields marked `add` collect from parallel research workers: each worker's list is appended.
"""

from dataclasses import dataclass
from operator import add
from typing import Annotated, TypedDict

from graph.llm import Models
from graph.schemas import (
    EpisodePlan,
    FactCheck,
    ResearchFact,
    ResearchPlan,
    ResearchQuestion,
    ScriptFact,
    ScriptScene,
    ShortIdea,
    ShortPlan,
    TokenUsage,
    TopicAssessment,
    TopicDecision,
    TopicInput,
    VideoInput,
)
from research.researcher import Research


class TopicState(TypedDict, total=False):
    """`topic` is the input; every other field is filled in by the node named beside it."""

    topic: TopicInput
    assessment: TopicAssessment  # assess_topic
    decision: TopicDecision  # decide_format
    research_plan: ResearchPlan  # plan_research
    facts: Annotated[list[ResearchFact], add]  # research_worker, one batch per worker
    source_ids: Annotated[list[str], add]  # research_worker: sources read (may repeat)
    checks: list[FactCheck]  # fact_check, then recheck_flagged; one per fact, same order
    fact_check_note: str  # why the fact check stopped
    episodes: EpisodePlan  # plan_episodes
    short_ideas: list[ShortIdea]  # plan_shorts, for a shorts-only topic (instead of episodes)
    # Tokens each LLM call used; the worker charges each node's share to the job.
    usage: Annotated[list[TokenUsage], add]


# What a node returns: only the keys it changed.
TopicUpdate = TopicState


class ResearchTask(TypedDict):
    """What one research worker gets (sent with `Send`)."""

    topic: TopicInput
    question: ResearchQuestion


@dataclass(frozen=True)
class GraphContext:
    """Injected into every node (`runtime.context`): no hidden globals."""

    models: Models
    research: Research


class ScriptState(TypedDict, total=False):
    """A video's script graph. `video` and `facts` are the input."""

    video: VideoInput
    facts: list[ScriptFact]  # the topic's supported facts; the writer cites them as [F#]
    scenes: list[ScriptScene]  # write_script, check_coverage, then the reviewer's edits
    changes: str  # what the reviewer asked to change; empty once written
    revisions: int  # rounds of requested changes so far
    approved: bool
    review_note: str  # for the reviewer: a revision that kept a section, or the revision limit
    shorts: list[ShortPlan]  # picked once, after the first draft, when the video asks for shorts
    usage: Annotated[list[TokenUsage], add]


ScriptUpdate = ScriptState


@dataclass(frozen=True)
class ScriptContext:
    """Injected into the script graph's nodes."""

    models: Models
    style_guide: str
