"""Sample topics and assessments shared by the graph and worker tests."""

from typing import Literal

from graph.schemas import (
    Breadth,
    ClaimVerdict,
    ClaimVerdicts,
    EpisodePlan,
    ExtractedFact,
    ExtractedFacts,
    PlannedVideo,
    ResearchPlan,
    ResearchQuestion,
    SourceKind,
    TopicAssessment,
    TopicInput,
    Verdict,
)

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


def research_plan(*kinds: SourceKind) -> ResearchPlan:
    return ResearchPlan(
        questions=[
            ResearchQuestion(kind=kind, question=f"What do {kind} sources say?", search_query=kind)
            for kind in kinds
        ]
    )


def extracted(*sources: int) -> ExtractedFacts:
    """One fact per number: the [S#] it cites (0 = none)."""
    return ExtractedFacts(
        facts=[ExtractedFact(claim=f"Claim citing S{n}", source=n) for n in sources]
    )


def verdicts(*given: Verdict) -> ClaimVerdicts:
    return ClaimVerdicts(
        verdicts=[
            ClaimVerdict(fact=n, verdict=verdict, reason=f"Excerpt is {verdict}")
            for n, verdict in enumerate(given, start=1)
        ]
    )


def episode_plan(videos: int) -> EpisodePlan:
    return EpisodePlan(
        videos=[
            PlannedVideo(
                title=f"Video {n}", outcomes=[f"Do thing {n}"], outline=["Intro", "Build", "Recap"]
            )
            for n in range(1, videos + 1)
        ]
    )
