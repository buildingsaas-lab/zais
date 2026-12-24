"""Dummy topic analysis: the same run the Analyzing screen showed in M2, about 40 seconds long.

M4 replaces it with the LangGraph analysis graph; the events it sends stay the same.
"""

from api.schemas.jobs import (
    DecisionEvent,
    ResearchTotalsEvent,
    ResearchWorkerEvent,
    StepEvent,
)
from api.status import Status
from workers.context import JobContext
from workers.jobs.moments import Moment, demo_usage, play


def worker(name: str, status: Status, progress: float, note: str) -> ResearchWorkerEvent:
    return ResearchWorkerEvent(name=name, status=status, progress=progress, note=note)


RUNNING, DONE, WAITING = Status.RUNNING, Status.DONE, Status.NOT_STARTED

MOMENTS = [
    Moment(
        "start",
        0,
        "Started topic_analyzer",
        0.02,
        [StepEvent(step="analyze", status=RUNNING)],
    ),
    Moment(
        "decide",
        4,
        "Decided: series of 3 videos",
        0.15,
        [
            DecisionEvent(
                format="series",
                videos=3,
                reason="Wide topic, 3 prerequisites, ~70 min of material",
            ),
            StepEvent(step="analyze", status=DONE),
            StepEvent(step="research", status=RUNNING),
        ],
        demo_usage(5_000, 1_000),
    ),
    Moment(
        "plan_questions",
        3,
        "Planner wrote 7 research questions",
        0.2,
        [
            worker("Web search", RUNNING, 0.2, "Searching"),
            worker("Docs", RUNNING, 0.1, "Reading"),
            worker("GitHub", WAITING, 0, "Queued"),
            worker("Papers", WAITING, 0, "Queued"),
        ],
        demo_usage(4_000, 1_200),
    ),
    Moment(
        "web_search",
        6,
        "Web search merged 6 sources, 2 duplicates removed",
        0.35,
        [
            worker("Web search", DONE, 1, "6 sources · done"),
            worker("GitHub", RUNNING, 0.2, "Reading 2 repos"),
            ResearchTotalsEvent(sources=6, facts=9),
        ],
        demo_usage(14_000, 2_000),
    ),
    Moment(
        "docs",
        4,
        "Docs worker saved 3 pages on interrupt()",
        0.45,
        [
            worker("Docs", DONE, 1, "3 pages · done"),
            worker("GitHub", RUNNING, 0.55, "Reading 2 repos"),
            ResearchTotalsEvent(sources=9, facts=14),
        ],
        demo_usage(12_000, 1_600),
    ),
    Moment(
        "github",
        5,
        "GitHub worker read the langgraph examples",
        0.55,
        [
            worker("GitHub", DONE, 1, "2 repos · done"),
            worker("Papers", RUNNING, 0.4, "Reading 1 paper"),
            ResearchTotalsEvent(sources=11, facts=17),
        ],
        demo_usage(8_000, 1_000),
    ),
    Moment(
        "papers",
        4,
        "Papers worker found nothing new",
        0.65,
        [
            worker("Papers", DONE, 1, "0 new · done"),
            StepEvent(step="research", status=DONE),
            StepEvent(step="fact_check", status=RUNNING),
        ],
        demo_usage(3_000, 400),
    ),
    Moment(
        "fact_check",
        6,
        "Fact check flagged 1 claim with a weak source",
        0.8,
        [
            ResearchTotalsEvent(sources=11, facts=24),
            StepEvent(step="fact_check", status=DONE),
            StepEvent(step="plan", status=RUNNING),
        ],
        demo_usage(16_000, 2_000),
    ),
    Moment(
        "episode_plan",
        6,
        "Episode plan ready for your review",
        1,
        [StepEvent(step="plan", status=Status.NEEDS_YOU)],
        demo_usage(8_000, 1_800),
    ),
]


async def analyze_demo(ctx: JobContext) -> None:
    await play(ctx, MOMENTS)
