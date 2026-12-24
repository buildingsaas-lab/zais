"""The topic graph against the real local model. Opt-in: `uv run pytest -m llm`.

Research uses canned passages (no web), so these check the model's answers against our schemas:
CLAUDE.md asks for that whenever the model or Ollama changes.
"""

from collections.abc import AsyncIterator
from typing import Any

import httpx
import pytest
from langgraph.checkpoint.memory import InMemorySaver

from api.config import get_settings
from graph.checkpointer import serializer
from graph.graph import build_topic_graph
from graph.llm import ConfiguredModels
from graph.nodes.write_script import UNSPOKEN
from graph.schemas import ScriptFact, TopicInput, VideoInput
from graph.script_graph import build_script_graph
from graph.state import GraphContext, ScriptContext
from research.tests.fakes import FakeResearch
from voice.style import load_style_guide

pytestmark = [pytest.mark.llm, pytest.mark.anyio]

F_STRINGS = (
    "Formatted string literals (f-strings) were added in Python 3.6 by PEP 498. An f-string is "
    "a string literal prefixed with f or F that contains expressions inside braces, which are "
    "evaluated at run time. A format specifier can follow the expression after a colon, as in "
    "f'{price:.2f}'. Since Python 3.8 the = specifier prints the expression text and its value."
)


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture
async def models() -> AsyncIterator[ConfiguredModels]:
    settings = get_settings()
    try:
        httpx.get(f"{settings.ollama_url}/api/tags", timeout=2).raise_for_status()
    except httpx.HTTPError:
        pytest.skip(f"Ollama not reachable at {settings.ollama_url}")
    nodes = [
        "assess_topic",
        "plan_research",
        "research_worker",
        "fact_check",
        "plan_episodes",
        "write_script",
        "check_coverage",
    ]
    configured = ConfiguredModels(
        {node: settings.model_analyze for node in nodes}, ollama_url=settings.ollama_url
    )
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
async def test_the_local_model_sizes_obvious_topics_correctly(
    models: ConfiguredModels, title: str, expected: str
) -> None:
    graph = build_topic_graph(InMemorySaver(serde=serializer()))
    config: Any = {"configurable": {"thread_id": title}}
    context = GraphContext(models=models, research=FakeResearch())

    result = await graph.ainvoke(
        {"topic": topic(title)}, config, context=context, interrupt_after=["decide_format"]
    )

    assert result["decision"].format == expected


async def test_the_local_model_researches_checks_and_plans_a_topic(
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


async def test_the_local_model_writes_a_script_that_passes_its_checks(
    models: ConfiguredModels,
) -> None:
    graph = build_script_graph(InMemorySaver(serde=serializer()))
    config: Any = {"configurable": {"thread_id": "script"}}
    video = VideoInput(
        topic_id="llm-test",
        video_id="llm-video",
        topic_title="Python f-strings",
        title="What is a Python f-string",
        audience="Beginner devs",
        target_minutes=2,
        outcomes=["Format values with f-strings"],
        outline=["What an f-string is", "Format specifiers"],
    )
    facts = [
        ScriptFact(claim="f-strings were added in Python 3.6 by PEP 498", source_id="s1"),
        ScriptFact(claim="A format specifier follows the expression after a colon", source_id="s1"),
        ScriptFact(claim="Since Python 3.8 the = specifier prints the expression", source_id="s2"),
    ]
    context = ScriptContext(models=models, style_guide=load_style_guide())

    await graph.ainvoke({"video": video, "facts": facts}, config, context=context)

    state = await graph.aget_state(config)
    assert state.next == ("review_script",), "written, checked, waiting for review"
    scenes = state.values["scenes"]
    assert {scene.section for scene in scenes} == set(video.outline)
    assert all(not UNSPOKEN.search(scene.narration) for scene in scenes)
    assert any(scene.claims for scene in scenes), "a script about facts cites some"
