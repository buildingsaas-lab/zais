"""Sample topics and assessments shared by the graph and worker tests."""

from typing import Literal

from graph.schemas import Breadth, TopicAssessment, TopicInput

TOPIC = TopicInput(
    topic_id="t-1",
    title="LangGraph human-in-the-loop",
    brief="A review step that survives restarts",
    audience="Intermediate devs",
    target_minutes=25,
)


def assessment(
    *,
    breadth: float = 0.9,
    label: Literal["Narrow", "Medium", "Wide"] = "Wide",
    prerequisites: int = 3,
    minutes: int = 70,
    outcomes: int = 3,
) -> TopicAssessment:
    return TopicAssessment(
        breadth=Breadth(label=label, score=breadth, reason="Covers several APIs"),
        prerequisites=[f"concept {n}" for n in range(prerequisites)],
        estimated_minutes=minutes,
        outcomes=[f"outcome {n}" for n in range(outcomes)],
        summary="Pausing a graph for review and resuming it later.",
    )


SERIES = assessment()
SINGLE = assessment(breadth=0.2, label="Narrow", prerequisites=1, minutes=8, outcomes=1)
