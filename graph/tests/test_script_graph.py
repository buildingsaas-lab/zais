from typing import Any

import pytest
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.types import Command

from graph.checkpointer import serializer
from graph.schemas import ReviewDecision, ScriptScene
from graph.script_graph import ScriptGraph, build_script_graph
from graph.state import ScriptContext
from graph.tests.fakes import ScriptedModels
from graph.tests.samples import SCRIPT_FACTS, VIDEO, first_draft, narration, section

pytestmark = pytest.mark.anyio
CONFIG: Any = {"configurable": {"thread_id": "script-job-1"}}
STYLE = "Short sentences."


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture
def graph() -> ScriptGraph:
    return build_script_graph(InMemorySaver(serde=serializer()))


async def run(graph: ScriptGraph, models: ScriptedModels, inputs: Any) -> None:
    context = ScriptContext(models=models, style_guide=STYLE)
    async for _ in graph.astream(inputs, CONFIG, context=context):
        pass


async def start(graph: ScriptGraph, models: ScriptedModels) -> None:
    await run(graph, models, {"video": VIDEO, "facts": SCRIPT_FACTS})


async def answer(
    graph: ScriptGraph, models: ScriptedModels, action: str, note: str = ""
) -> list[ScriptScene]:
    scenes: list[ScriptScene] = (await graph.aget_state(CONFIG)).values["scenes"]
    decision = ReviewDecision.model_validate({"action": action, "note": note, "scenes": scenes})
    await run(graph, models, Command(resume=decision.model_dump()))
    return scenes


async def test_the_script_is_written_checked_then_waits_for_review(graph: ScriptGraph) -> None:
    models = ScriptedModels(first_draft())

    await start(graph, models)

    state = await graph.aget_state(CONFIG)
    assert state.next == ("review_script",)
    assert state.tasks[0].interrupts[0].value == {"revisions": 0}
    scenes = state.values["scenes"]
    assert [(s.section, [c.source_id for c in s.claims]) for s in scenes] == [
        ("Why pause", ["src-1"]),
        ("How to resume", ["src-2", "src-1"]),  # the check found fact 1 backs it too
    ]
    assert scenes[0].flagged_sentences == ["Interrupt word word word word."]
    assert scenes[1].flagged_sentences == []
    prompt = models.calls[0][0].content
    assert "Short sentences." in prompt and "[F2] Command resumes it" in prompt


async def test_a_section_breaking_the_rules_is_written_again(graph: ScriptGraph) -> None:
    replies = first_draft()
    looping = "Review it before it runs. Review it before it runs. "
    bad = section(
        ("Call interrupt() to pause, then (later) resume. " + looping + narration(4), [3])
    )
    models = ScriptedModels([bad, *replies])

    await start(graph, models)

    retry = models.calls[1][-1].content
    assert "scene 1 has 16 words, needs 30 to 160" in retry  # the repeat was dropped
    assert 'symbols a voice can\'t say: "(later)"' in retry  # interrupt() was cleaned up
    assert "cites [F3], but there are only 2 facts" in retry
    assert (await graph.aget_state(CONFIG)).next == ("review_script",)


async def test_approving_keeps_the_reviewers_edits_and_finishes(graph: ScriptGraph) -> None:
    models = ScriptedModels(first_draft())
    await start(graph, models)
    state = await graph.aget_state(CONFIG)
    edited = [state.values["scenes"][0].model_copy(update={"narration": "My own words."})]
    decision = ReviewDecision(action="approve", scenes=edited)

    await run(graph, models, Command(resume=decision.model_dump()))

    state = await graph.aget_state(CONFIG)
    assert state.next == ()
    assert state.values["approved"] is True
    assert [s.narration for s in state.values["scenes"]] == ["My own words."]


async def test_requested_changes_rewrite_from_the_current_draft(graph: ScriptGraph) -> None:
    models = ScriptedModels(first_draft() + first_draft())
    await start(graph, models)

    await answer(graph, models, "revise", note="Less jargon")

    state = await graph.aget_state(CONFIG)
    assert state.next == ("review_script",)
    assert state.values["revisions"] == 1
    revision_prompt = models.calls[4][0].content
    assert "The reviewer asked: Less jargon" in revision_prompt
    assert "Scene 1: Pausing word" in revision_prompt  # this section's current draft


async def test_a_revision_that_fails_keeps_the_reviewers_draft(graph: ScriptGraph) -> None:
    shorter = section((narration(60, "Shorter"), [1]))  # under half the target: fine when cutting
    too_short = section((narration(10, "Tiny"), [2]))
    models = ScriptedModels(first_draft() + [shorter, *[too_short] * 3, *first_draft()[2:]])
    await start(graph, models)
    resuming = (await graph.aget_state(CONFIG)).values["scenes"][1].narration

    await answer(graph, models, "revise", note="Cut the repetition")

    state = await graph.aget_state(CONFIG)
    assert state.next == ("review_script",), "back to review, not failed"
    narrations = [s.narration for s in state.values["scenes"]]
    assert narrations[0].startswith("Shorter") and narrations[1] == resuming
    assert state.values["review_note"].startswith("Couldn't revise section 2")


async def test_changes_stop_after_two_rounds(graph: ScriptGraph) -> None:
    models = ScriptedModels(first_draft() * 3)
    await start(graph, models)
    await answer(graph, models, "revise", note="One")
    await answer(graph, models, "revise", note="Two")

    await answer(graph, models, "revise", note="Three")

    state = await graph.aget_state(CONFIG)
    assert state.next == ("review_script",), "still waiting: approve or edit"
    assert state.values["revisions"] == 2
    assert state.values["review_note"].startswith("Changes already requested 2 times")
    assert len(models.calls) == 12, "a third round writes nothing"


def test_a_sentence_said_twice_in_a_section_is_said_once() -> None:
    written = section(
        ("Pause the graph first. Then review it. Then review it.", [1]),
        ("Pause the graph first. It waits for you.", [1]),
    )

    assert [scene.narration for scene in written.scenes] == [
        "Pause the graph first. Then review it. Then review it.",  # 3 words: may repeat
        "It waits for you.",
    ]
