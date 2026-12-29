"""Shorts: picked from a long video's first draft, then each written as its own short script."""

from typing import Any

import pytest
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.types import Command

from graph.checkpointer import serializer
from graph.nodes.write_script import SHORT_SECTION
from graph.schemas import (
    ReviewDecision,
    ScriptScene,
    ShortIdea,
    ShortPlan,
    ShortPlans,
    VideoInput,
)
from graph.script_graph import ScriptGraph, build_script_graph
from graph.state import ScriptContext
from graph.tests.fakes import ScriptedModels
from graph.tests.samples import (
    SCRIPT_FACTS,
    SHORT_PLAN,
    VIDEO,
    coverage,
    first_draft,
    narration,
    section,
    short_draft,
)

pytestmark = pytest.mark.anyio
CONFIG: Any = {"configurable": {"thread_id": "script-job-1"}}
WITH_SHORTS = VIDEO.model_copy(update={"shorts": True})
PLAN = SHORT_PLAN
SHORT = VideoInput(
    **VIDEO.model_dump(exclude={"format", "short", "excerpt", "video_id", "stand_alone"}),
    video_id="v-short",
    format="short",
    short=PLAN,
    excerpt=["Pausing word word word."],
)
# A shorts-only topic's short: no long video, so no excerpt, and the title is its own.
STAND_ALONE = VideoInput(
    **VIDEO.model_dump(exclude={"format", "short", "excerpt", "video_id", "title", "stand_alone"}),
    video_id="v-alone",
    title=PLAN.title,
    format="short",
    short=ShortIdea(**PLAN.model_dump(exclude={"scenes"})),
    stand_alone=True,
)


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture
def graph() -> ScriptGraph:
    return build_script_graph(InMemorySaver(serde=serializer()))


async def run(graph: ScriptGraph, models: ScriptedModels, inputs: Any) -> None:
    context = ScriptContext(models=models, style_guide="Short sentences.")
    async for _ in graph.astream(inputs, CONFIG, context=context):
        pass


def picks(*plans: ShortPlan) -> ShortPlans:
    return ShortPlans(shorts=list(plans))


async def test_a_long_video_with_shorts_picks_them_before_its_review(graph: ScriptGraph) -> None:
    other = PLAN.model_copy(update={"title": "Resume with Command", "scenes": [2]})
    models = ScriptedModels([*first_draft(), picks(PLAN, other)])

    await run(graph, models, {"video": WITH_SHORTS, "facts": SCRIPT_FACTS})

    state = await graph.aget_state(CONFIG)
    assert state.next == ("review_script",)
    assert [short.title for short in state.values["shorts"]] == [PLAN.title, other.title]
    prompt = str(models.calls[-1][0].content)
    assert "1. [Why pause] Scene 1: Pausing" in prompt  # the draft, numbered by scene


async def test_shorts_are_picked_once_not_again_on_a_revision(graph: ScriptGraph) -> None:
    revision = [section((narration(150, "Again"), [1])), section((narration(150, "More"), [2]))]
    checks = [coverage((True, 1)), coverage((True, 2))]
    models = ScriptedModels([*first_draft(), picks(PLAN), *revision, *checks])
    await run(graph, models, {"video": WITH_SHORTS, "facts": SCRIPT_FACTS})
    scenes: list[ScriptScene] = (await graph.aget_state(CONFIG)).values["scenes"]
    decision = ReviewDecision(action="revise", note="Tighter", scenes=scenes)

    await run(graph, models, Command(resume=decision.model_dump()))

    state = await graph.aget_state(CONFIG)
    assert state.next == ("review_script",) and state.values["shorts"] == [PLAN]
    assert all("Pick up to" not in str(call[0].content) for call in models.calls[5:])


async def test_a_long_video_without_shorts_skips_picking(graph: ScriptGraph) -> None:
    models = ScriptedModels(first_draft())

    await run(graph, models, {"video": VIDEO, "facts": SCRIPT_FACTS})

    assert "shorts" not in (await graph.aget_state(CONFIG)).values


async def test_a_pick_that_keeps_failing_still_sends_the_script_to_review(
    graph: ScriptGraph,
) -> None:
    nowhere = PLAN.model_copy(update={"scenes": [9]})
    models = ScriptedModels([*first_draft(), *[picks(nowhere)] * 3])

    await run(graph, models, {"video": WITH_SHORTS, "facts": SCRIPT_FACTS})

    state = await graph.aget_state(CONFIG)
    assert state.next == ("review_script",) and state.values["shorts"] == []
    assert "names scene 9; the script has 2" in state.values["review_note"]


async def test_a_short_is_written_as_one_section_from_its_hook(graph: ScriptGraph) -> None:
    models = ScriptedModels(short_draft(40, 40, 30))

    await run(graph, models, {"video": SHORT, "facts": SCRIPT_FACTS})

    state = await graph.aget_state(CONFIG)
    assert state.next == ("review_script",)
    scenes = state.values["scenes"]
    assert [scene.section for scene in scenes] == [SHORT_SECTION] * 3
    assert scenes[0].claims[0].source_id == "src-1"
    prompt = str(models.calls[0][0].content)
    assert PLAN.hook in prompt and "Pausing word word word." in prompt
    assert "the full video is on the channel" in prompt
    assert "Pick up to" not in prompt


async def test_a_stand_alone_short_is_written_from_the_facts_alone(graph: ScriptGraph) -> None:
    models = ScriptedModels(short_draft(40, 40, 30))

    await run(graph, models, {"video": STAND_ALONE, "facts": SCRIPT_FACTS})

    state = await graph.aget_state(CONFIG)
    assert state.next == ("review_script",)
    assert [scene.section for scene in state.values["scenes"]] == [SHORT_SECTION] * 3
    prompt = str(models.calls[0][0].content)
    assert PLAN.hook in prompt and "there is no long video" in prompt
    assert "full video" not in prompt and "comes from the YouTube video" not in prompt


async def test_a_short_over_a_minute_goes_back_to_the_writer(graph: ScriptGraph) -> None:
    models = ScriptedModels([short_draft(60, 60, 60)[0], *short_draft(50, 50)])

    await run(graph, models, {"video": SHORT, "facts": SCRIPT_FACTS})

    retry = str(models.calls[1][-1].content)
    assert "the narration has 180 words, at most 150" in retry
    assert len((await graph.aget_state(CONFIG)).values["scenes"]) == 2
