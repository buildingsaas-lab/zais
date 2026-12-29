from typing import Any

import pytest
from langgraph.checkpoint.memory import InMemorySaver

from api.schemas.jobs import job_event_adapter
from graph.checkpointer import serializer
from graph.graph import TopicGraph, build_topic_graph
from graph.llm import StructuredOutputError
from graph.schemas import ShortIdea, ShortIdeas, TopicInput
from graph.state import GraphContext
from graph.tests.fakes import ScriptedModels
from graph.tests.samples import (
    SERIES,
    SINGLE,
    TOPIC,
    episode_plan,
    extracted,
    research_plan,
    verdicts,
)
from research.tests.fakes import FakeResearch

pytestmark = pytest.mark.anyio
CONFIG: Any = {"configurable": {"thread_id": "job-1"}}


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture
def graph() -> TopicGraph:
    return build_topic_graph(InMemorySaver(serde=serializer()))


async def run(
    graph: TopicGraph, models: ScriptedModels, research: FakeResearch, topic: TopicInput = TOPIC
) -> list[Any]:
    """Runs the graph to the end; returns the events it sent."""
    context = GraphContext(models=models, research=research)
    return [
        job_event_adapter.validate_python(event)
        async for event in graph.astream(
            {"topic": topic}, CONFIG, context=context, stream_mode="custom"
        )
    ]


def ideas(*titles: str, hook: str = "Your agent just paid the wrong invoice.") -> ShortIdeas:
    return ShortIdeas(
        shorts=[
            ShortIdea(title=title, hook=hook, idea=f"The idea of {title}", why="It lands alone")
            for title in titles
        ]
    )


async def test_a_shorts_only_topic_is_researched_then_planned_as_shorts(graph: TopicGraph) -> None:
    models = ScriptedModels(
        [
            SERIES,  # a series by the rubric, but shorts were asked for
            research_plan("web"),
            extracted(1, 2),
            verdicts("supported", "supported"),
            ideas("Pause in one line", "Resume with Command"),
        ]
    )

    events = await run(
        graph, models, FakeResearch(), TOPIC.model_copy(update={"shorts_only": True})
    )

    values = (await graph.aget_state(CONFIG)).values
    assert (values["decision"].format, values["decision"].videos) == ("shorts", 3)
    assert [idea.title for idea in values["short_ideas"]] == [
        "Pause in one line",
        "Resume with Command",
    ]
    assert "episodes" not in values
    (decision,) = [event for event in events if event.type == "decision"]
    assert (decision.format, decision.signals) == ("shorts", [])
    prompt = str(models.calls[-1][0].content)
    assert "There is no long video" in prompt and "Claim citing S1" in prompt
    assert ("plan", "done") in [(e.step, e.status) for e in events if e.type == "step"]


async def test_planned_shorts_need_short_hooks_and_their_own_titles(graph: TopicGraph) -> None:
    long_hook = " ".join(["word"] * 21)
    models = ScriptedModels(
        [
            SINGLE,
            research_plan("web"),
            extracted(1),
            verdicts("supported"),
            ideas("Same", "same", hook=long_hook),
            ideas("Pause in one line"),
        ]
    )

    await run(graph, models, FakeResearch(), TOPIC.model_copy(update={"shorts_only": True}))

    retry = str(models.calls[-1][-1].content)
    assert "short 1's hook is over 20 words" in retry and "the same title" in retry
    assert len((await graph.aget_state(CONFIG)).values["short_ideas"]) == 1


async def test_a_series_is_researched_checked_and_planned(graph: TopicGraph) -> None:
    models = ScriptedModels(
        [
            SERIES,
            research_plan("web", "docs"),
            extracted(1, 2),
            extracted(1, 2),
            verdicts("supported", "supported", "supported", "supported"),
            episode_plan(3),
        ]
    )
    research = FakeResearch()

    events = await run(graph, models, research)

    values = (await graph.aget_state(CONFIG)).values
    assert [fact.source_id for fact in values["facts"]] == ["web-1", "web-2", "docs-1", "docs-2"]
    assert all(check.verdict == "supported" and check.round == 1 for check in values["checks"])
    assert values["fact_check_note"] == "All 4 facts supported in round 1"
    assert [video.title for video in values["episodes"].videos] == ["Video 1", "Video 2", "Video 3"]
    assert sorted(kind for kind, _ in research.gathered) == ["docs", "web"]
    assert len(values["usage"]) == 6  # one per LLM call: assess, plan, 2 workers, check, episodes
    steps = [(e.step, e.status) for e in events if e.type == "step"]
    assert steps == [
        ("analyze", "running"),
        ("analyze", "done"),
        ("research", "running"),
        ("research", "done"),
        ("fact_check", "running"),
        ("fact_check", "done"),
        ("plan", "running"),
        ("plan", "done"),
    ]
    finished = {e.name: e.note for e in events if e.type == "worker" and e.status == "done"}
    assert finished == {"Web search": "2 sources · 2 facts", "Docs": "2 sources · 2 facts"}


async def test_flagged_facts_get_one_more_round_then_stop(graph: TopicGraph) -> None:
    models = ScriptedModels(
        [
            SINGLE,
            research_plan("web"),
            extracted(1, 2, 1),
            verdicts("supported", "disputed", "unsourced"),
            verdicts("supported", "disputed"),  # round 2, the two flagged facts
            episode_plan(1),
        ]
    )
    research = FakeResearch()

    await run(graph, models, research)

    checks = (await graph.aget_state(CONFIG)).values["checks"]
    assert [(c.verdict, c.round) for c in checks] == [
        ("supported", 1),
        ("supported", 2),
        ("disputed", 2),
    ]
    assert (await graph.aget_state(CONFIG)).values["fact_check_note"] == (
        "Round 2 (last): 1 of 2 flagged facts now supported; 1 still flagged"
    )
    # Round 2 searched the web again for each flagged claim.
    assert research.gathered[1:] == [("web", "Claim citing S2"), ("web", "Claim citing S1")]


async def test_a_fact_without_a_source_is_searched_for_in_round_2(graph: TopicGraph) -> None:
    models = ScriptedModels(
        [
            SINGLE,
            research_plan("web"),
            extracted(1, 0),
            verdicts("supported"),  # round 1 asks only about the sourced fact
            verdicts("supported"),  # round 2: the unsourced fact, against a newly found source
            episode_plan(1),
        ]
    )

    await run(graph, models, FakeResearch())

    values = (await graph.aget_state(CONFIG)).values
    assert values["facts"][1].source_id is None
    assert [(c.verdict, c.round) for c in values["checks"]] == [("supported", 1), ("supported", 2)]
    assert values["checks"][1].source_id == "web-1"


async def test_the_episode_plan_is_retried_until_it_has_the_decided_count(
    graph: TopicGraph,
) -> None:
    models = ScriptedModels(
        [
            SERIES,
            research_plan("web"),
            extracted(1),
            verdicts("supported"),
            episode_plan(2),  # the decision says 3
            episode_plan(3),
        ]
    )

    await run(graph, models, FakeResearch())

    assert len((await graph.aget_state(CONFIG)).values["episodes"].videos) == 3
    retry = models.calls[-1][-1].content
    assert retry == "That answer was invalid: Plan exactly 3 videos, not 2.\nAnswer again."


async def test_episode_titles_that_differ_only_by_part_number_are_retried(
    graph: TopicGraph,
) -> None:
    numbered = episode_plan(3)
    for n, video in enumerate(numbered.videos, start=1):
        video.title = f"LangGraph interrupts - Part {n}"
    models = ScriptedModels(
        [
            SERIES,
            research_plan("web"),
            extracted(1),
            verdicts("supported"),
            numbered,
            episode_plan(3),
        ]
    )

    await run(graph, models, FakeResearch())

    titles = [v.title for v in (await graph.aget_state(CONFIG)).values["episodes"].videos]
    assert titles == ["Video 1", "Video 2", "Video 3"]
    assert "its own title" in models.calls[-1][-1].content


async def test_a_research_plan_repeating_a_kind_is_refused(graph: TopicGraph) -> None:
    repeated = research_plan("web", "web")
    models = ScriptedModels([SINGLE, repeated, repeated, repeated])

    with pytest.raises(StructuredOutputError, match="repeated: web"):
        await run(graph, models, FakeResearch())


async def test_a_worker_with_no_sources_adds_no_facts(graph: TopicGraph) -> None:
    models = ScriptedModels(
        [
            SINGLE,
            research_plan("web", "paper"),
            extracted(1),
            verdicts("supported"),
            episode_plan(1),
        ]
    )

    events = await run(graph, models, FakeResearch(sources={"paper": 0}))

    assert len((await graph.aget_state(CONFIG)).values["facts"]) == 1
    assert any(e.type == "worker" and e.note == "No sources found" for e in events)
