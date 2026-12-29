"""The topic and script graphs against real models. Opt-in: `uv run pytest -m llm` runs them on
the local model (Ollama), `-m claude_code` on the models configured for each node through Claude
Code, on its signed-in plan, with no API fallback.

Research uses canned passages (no web), so these check the models' answers against our schemas:
CLAUDE.md asks for that whenever a model, Ollama or Claude Code changes.
"""

from collections.abc import AsyncIterator
from typing import Any

import httpx
import pytest
from langgraph.checkpoint.memory import InMemorySaver

from api.config import get_settings
from graph.checkpointer import serializer
from graph.claude_code import PROVIDER as CLAUDE_CODE
from graph.graph import build_topic_graph
from graph.llm import ConfiguredModels
from graph.nodes.write_script import SHORT_SECTION, SHORT_WORDS, UNSPOKEN
from graph.schemas import MAX_SHORTS, ScriptFact, TopicInput, VideoInput
from graph.script_graph import build_script_graph
from graph.state import GraphContext, ScriptContext
from research.tests.fakes import FakeResearch
from voice.style import load_style_guide

pytestmark = pytest.mark.anyio
LOCAL_MODEL = "ollama:qwen3:8b"
NODES = [
    "assess_topic",
    "plan_research",
    "research_worker",
    "fact_check",
    "plan_episodes",
    "plan_shorts",
    "write_script",
    "check_coverage",
    "pick_shorts",
]

F_STRINGS = (
    "Formatted string literals (f-strings) were added in Python 3.6 by PEP 498. An f-string is "
    "a string literal prefixed with f or F that contains expressions inside braces, which are "
    "evaluated at run time. A format specifier can follow the expression after a colon, as in "
    "f'{price:.2f}'. Since Python 3.8 the = specifier prints the expression text and its value."
)


F_STRING_VIDEO = VideoInput(
    topic_id="llm-test",
    video_id="llm-video",
    topic_title="Python f-strings",
    title="What is a Python f-string",
    audience="Beginner devs",
    target_minutes=2,
    outcomes=["Format values with f-strings"],
    outline=["What an f-string is", "Format specifiers"],
)
F_STRING_FACTS = [
    ScriptFact(claim="f-strings were added in Python 3.6 by PEP 498", source_id="s1"),
    ScriptFact(claim="A format specifier follows the expression after a colon", source_id="s1"),
    ScriptFact(claim="Since Python 3.8 the = specifier prints the expression", source_id="s2"),
]


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture(
    params=[
        pytest.param("local", marks=pytest.mark.llm),
        pytest.param("claude-code", marks=pytest.mark.claude_code),
    ]
)
async def models(request: pytest.FixtureRequest) -> AsyncIterator[ConfiguredModels]:
    settings = get_settings()
    if request.param == "local":
        try:
            httpx.get(f"{settings.ollama_url}/api/tags", timeout=2).raise_for_status()
        except httpx.HTTPError:
            pytest.skip(f"Ollama not reachable at {settings.ollama_url}")
        by_node = dict.fromkeys(NODES, LOCAL_MODEL)
        configured = ConfiguredModels(by_node, ollama_url=settings.ollama_url)
    else:
        by_node = {node: settings.models_by_node()[node] for node in NODES}
        if not all(model.startswith(f"{CLAUDE_CODE}:") for model in by_node.values()):
            pytest.skip("Not every node is set to Claude Code (MODEL_* in api/.env)")
        configured = ConfiguredModels(by_node, claude_code_fallback="")  # never the API
        if problem := await configured.claude_code.signed_in():
            pytest.skip(problem)
    yield configured
    await configured.unload()


def topic(title: str) -> TopicInput:
    return TopicInput(
        topic_id="llm-test", title=title, audience="Intermediate devs", target_minutes=25
    )


@pytest.mark.parametrize(
    ("title", "expected"),
    [
        ("What is a Python f-string", "single"),
        ("Building a SaaS with FastAPI, Next.js, Postgres, auth, billing and deploys", "series"),
    ],
)
async def test_the_model_sizes_obvious_topics_correctly(
    models: ConfiguredModels, title: str, expected: str
) -> None:
    graph = build_topic_graph(InMemorySaver(serde=serializer()))
    config: Any = {"configurable": {"thread_id": title}}
    context = GraphContext(models=models, research=FakeResearch())

    result = await graph.ainvoke(
        {"topic": topic(title)}, config, context=context, interrupt_after=["decide_format"]
    )

    assert result["decision"].format == expected


async def test_the_models_research_check_and_plan_a_topic(
    models: ConfiguredModels,
) -> None:
    graph = build_topic_graph(InMemorySaver(serde=serializer()))
    config: Any = {"configurable": {"thread_id": "full"}}
    context = GraphContext(models=models, research=FakeResearch(text=F_STRINGS))

    result = await graph.ainvoke(
        {"topic": topic("What is a Python f-string")}, config, context=context
    )

    assert result["research_plan"].questions
    assert result["facts"], "the model found no facts in a passage full of them"
    assert len(result["checks"]) == len(result["facts"])
    assert any(check.verdict == "supported" for check in result["checks"])
    assert len(result["episodes"].videos) == result["decision"].videos


async def test_the_models_write_a_script_that_passes_its_checks(
    models: ConfiguredModels,
) -> None:
    graph = build_script_graph(InMemorySaver(serde=serializer()))
    config: Any = {"configurable": {"thread_id": "script"}}
    video = F_STRING_VIDEO
    context = ScriptContext(models=models, style_guide=load_style_guide())

    await graph.ainvoke({"video": video, "facts": F_STRING_FACTS}, config, context=context)

    state = await graph.aget_state(config)
    assert state.next == ("review_script",), "written, checked, waiting for review"
    scenes = state.values["scenes"]
    assert {scene.section for scene in scenes} == set(video.outline)
    assert all(not UNSPOKEN.search(scene.narration) for scene in scenes)
    assert any(scene.claims for scene in scenes), "a script about facts cites some"


async def test_the_models_pick_shorts_and_write_one_for_9_16(models: ConfiguredModels) -> None:
    graph = build_script_graph(InMemorySaver(serde=serializer()))
    long_config: Any = {"configurable": {"thread_id": "long"}}
    context = ScriptContext(models=models, style_guide=load_style_guide())
    video = F_STRING_VIDEO.model_copy(update={"shorts": True})

    await graph.ainvoke({"video": video, "facts": F_STRING_FACTS}, long_config, context=context)
    long_state = await graph.aget_state(long_config)
    scenes, shorts = long_state.values["scenes"], long_state.values["shorts"]

    assert long_state.next == ("review_script",)
    assert 1 <= len(shorts) <= MAX_SHORTS, long_state.values.get("review_note")
    assert all(1 <= n <= len(scenes) for short in shorts for n in short.scenes)

    pick = shorts[0]
    short = F_STRING_VIDEO.model_copy(
        update={
            "video_id": "llm-short",
            "format": "short",
            "outcomes": [pick.idea],
            "outline": [SHORT_SECTION],
            "short": pick,
            "excerpt": [scenes[n - 1].narration for n in pick.scenes],
        }
    )
    short_config: Any = {"configurable": {"thread_id": "short"}}
    await graph.ainvoke({"video": short, "facts": F_STRING_FACTS}, short_config, context=context)
    short_state = await graph.aget_state(short_config)
    written = short_state.values["scenes"]
    words = sum(len(scene.narration.split()) for scene in written)

    assert short_state.next == ("review_script",), "a short waits for its own review"
    assert 2 <= len(written) <= 4 and SHORT_WORDS[0] <= words <= SHORT_WORDS[1]
    assert "shorts" not in short_state.values or not short_state.values["shorts"]


async def test_the_models_plan_a_shorts_only_topic_and_write_a_short(
    models: ConfiguredModels,
) -> None:
    """Shorts only: researched as usual, then up to 3 stand-alone shorts, one written for 9:16."""
    topic_graph = build_topic_graph(InMemorySaver(serde=serializer()))
    topic_config: Any = {"configurable": {"thread_id": "shorts-only"}}
    research = GraphContext(models=models, research=FakeResearch(text=F_STRINGS))
    shorts_only = topic("What is a Python f-string").model_copy(update={"shorts_only": True})

    planned = await topic_graph.ainvoke({"topic": shorts_only}, topic_config, context=research)

    assert planned["decision"].format == "shorts" and "episodes" not in planned
    ideas = planned["short_ideas"]
    assert 1 <= len(ideas) <= MAX_SHORTS

    script_graph = build_script_graph(InMemorySaver(serde=serializer()))
    short_config: Any = {"configurable": {"thread_id": "stand-alone"}}
    short = F_STRING_VIDEO.model_copy(
        update={
            "video_id": "llm-stand-alone",
            "title": ideas[0].title,
            "format": "short",
            "outcomes": [ideas[0].idea],
            "outline": [SHORT_SECTION],
            "short": ideas[0],
            "stand_alone": True,
        }
    )
    context = ScriptContext(models=models, style_guide=load_style_guide())
    await script_graph.ainvoke(
        {"video": short, "facts": F_STRING_FACTS}, short_config, context=context
    )
    state = await script_graph.aget_state(short_config)
    written = state.values["scenes"]
    words = sum(len(scene.narration.split()) for scene in written)

    assert state.next == ("review_script",), "a short waits for its own review"
    assert 2 <= len(written) <= 4 and SHORT_WORDS[0] <= words <= SHORT_WORDS[1]
    assert not any("full video" in scene.narration.lower() for scene in written)
