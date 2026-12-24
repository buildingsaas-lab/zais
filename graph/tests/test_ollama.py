"""The topic graph against the real local model. Opt-in: `uv run pytest -m llm`."""

from collections.abc import AsyncIterator
from typing import Any

import httpx
import pytest
from langgraph.checkpoint.memory import InMemorySaver

from api.config import get_settings
from graph.checkpointer import serializer
from graph.graph import build_topic_graph
from graph.llm import ConfiguredModels
from graph.schemas import TopicInput
from graph.state import GraphContext

pytestmark = [pytest.mark.llm, pytest.mark.anyio]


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
    configured = ConfiguredModels({"assess_topic": settings.model_analyze}, settings.ollama_url)
    yield configured
    await configured.unload()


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
    topic = TopicInput(
        topic_id="llm-test", title=title, audience="Intermediate devs", target_minutes=25
    )
    config: Any = {"configurable": {"thread_id": title}}

    result = await graph.ainvoke({"topic": topic}, config, context=GraphContext(models=models))

    assert result["decision"].format == expected
