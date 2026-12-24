"""The topic graph's state, and the dependencies its nodes get at run time."""

from dataclasses import dataclass
from typing import NotRequired, TypedDict

from graph.llm import Models
from graph.schemas import TokenUsage, TopicAssessment, TopicDecision, TopicInput


class TopicState(TypedDict):
    topic: TopicInput
    assessment: NotRequired[TopicAssessment]
    decision: NotRequired[TopicDecision]
    # Tokens the node that just ran used; the worker charges them to the job.
    usage: NotRequired[TokenUsage | None]


class TopicUpdate(TypedDict, total=False):
    """What a node returns: only the keys it changed."""

    assessment: TopicAssessment
    decision: TopicDecision
    usage: TokenUsage | None


@dataclass(frozen=True)
class GraphContext:
    """Injected into every node (`runtime.context`): no hidden globals."""

    models: Models
