from typing import Any

import pytest
from langgraph.checkpoint.memory import InMemorySaver

from api.schemas.jobs import job_event_adapter
from graph.checkpointer import serializer
from graph.graph import build_topic_graph
from graph.state import GraphContext
from graph.tests.fakes import ScriptedModels
from graph.tests.samples import SERIES, TOPIC

pytestmark = pytest.mark.anyio


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


async def test_the_topic_graph_assesses_then_decides_and_streams_events() -> None:
    graph = build_topic_graph(InMemorySaver(serde=serializer()))
    config: Any = {"configurable": {"thread_id": "job-1"}}
    context = GraphContext(models=ScriptedModels([SERIES]))

    sent = [
        job_event_adapter.validate_python(event).type
        async for event in graph.astream(
            {"topic": TOPIC}, config, context=context, stream_mode="custom"
        )
    ]

    assert sent == ["step", "log", "log", "decision", "step", "log"]
    state = await graph.aget_state(config)
    assert state.next == ()
    assert state.values["decision"].format == "series"
    assert state.values["decision"].videos == 3
