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
    TokenUsage,
    TopicAssessment,
    TopicDecision,
    TopicInput,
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
