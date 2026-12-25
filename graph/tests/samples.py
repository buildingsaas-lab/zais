"""Sample topics and assessments shared by the graph and worker tests."""

from typing import Literal

from pydantic import BaseModel

from graph.schemas import (
    Breadth,
    ClaimVerdict,
    ClaimVerdicts,
    DraftClaim,
    DraftScene,
    EpisodePlan,
    ExtractedFact,
    ExtractedFacts,
    PlannedVideo,
    ResearchPlan,
    ResearchQuestion,
    ScriptFact,
    ScriptSection,
    SentenceCheck,
    SentenceChecks,
    ShortPlan,
    SourceKind,
    TopicAssessment,
    TopicInput,
    Verdict,
    VideoInput,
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


# ── Script ───────────────────────────────────────────────────────────────────

VIDEO = VideoInput(
    topic_id="t-1",
    video_id="v-1",
    topic_title="LangGraph human-in-the-loop",
    title="Pausing a graph for review",
    audience="Intermediate devs",
    target_minutes=2,  # 150 words over 2 sections: about 150 words each
    outcomes=["Pause a graph with interrupt"],
    outline=["Why pause", "How to resume"],
)
SCRIPT_FACTS = [
    ScriptFact(claim="interrupt pauses the graph", source_id="src-1"),
    ScriptFact(claim="Command resumes it", source_id="src-2"),
]


def narration(words: int, start: str = "Word") -> str:
    """A spoken sentence of `words` words."""
    return " ".join([start] + ["word"] * (words - 1)) + "."


def section(*scenes: tuple[str, list[int]]) -> ScriptSection:
    """Scenes as (narration, [F# it cites])."""
    return ScriptSection(
        scenes=[
            DraftScene(
                title=f"Scene {n}",
                narration=text,
                on_screen_text="A short headline",
                visual="title_card",
                claims=[DraftClaim(text=f"Fact {f}", fact=f) for f in facts],
            )
            for n, (text, facts) in enumerate(scenes, start=1)
        ]
    )


def coverage(*answers: tuple[bool, int]) -> SentenceChecks:
    """One (factual, claim number) per sentence, in order."""
    return SentenceChecks(
        sentences=[
            SentenceCheck(sentence=n, factual=factual, claim=claim)
            for n, (factual, claim) in enumerate(answers, start=1)
        ]
    )


def first_draft() -> list[BaseModel | str]:
    """The model's replies for VIDEO: two sections of one scene each, then their coverage
    checks. Scene 1's second sentence states a fact no claim covers."""
    return [
        section((narration(150, "Pausing") + " " + narration(5, "Interrupt"), [1])),
        section((narration(150, "Resuming"), [2])),
        coverage((False, 0), (True, 0)),
        coverage((True, 1)),
    ]


SHORT_PLAN = ShortPlan(
    title="Pause a graph in one line",
    hook="Your agent just paid the wrong invoice.",
    idea="interrupt pauses the graph until a person answers",
    scenes=[1],
    why="A real risk and its fix, in under a minute",
)


def short_draft(*words: int) -> list[BaseModel | str]:
    """A short of one scene per count of words, then its coverage check (one section)."""
    scenes = [(narration(count, f"Part{n}"), [1]) for n, count in enumerate(words, start=1)]
    return [section(*scenes), coverage(*[(True, 1) for _ in words])]
