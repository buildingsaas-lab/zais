from typing import Any

import pytest
from langchain_core.messages import HumanMessage

from graph.llm import (
    CLAUDE_MAX_TOKENS,
    LONG_ANSWER_TOKENS,
    MAX_RETRIES,
    ConfiguredModels,
    StructuredOutputError,
    ask_structured,
)
from graph.schemas import TopicAssessment
from graph.tests.fakes import ScriptedModels
from graph.tests.samples import SERIES

pytestmark = pytest.mark.anyio
INVALID = '{"breadth": "very"}'


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


async def ask(models: ScriptedModels) -> TopicAssessment:
    answer, _usage = await ask_structured(
        models.structured("assess_topic", TopicAssessment, think=False),
        TopicAssessment,
        [HumanMessage("Assess this topic")],
        model_name=models.model,
        run_name="t/-/assess_topic",
    )
    return answer


async def test_a_valid_answer_is_returned_with_its_tokens() -> None:
    models = ScriptedModels([SERIES])

    answer, usage = await ask_structured(
        models.structured("assess_topic", TopicAssessment, think=False),
        TopicAssessment,
        [HumanMessage("Assess this topic")],
        model_name="scripted",
        run_name="t/-/assess_topic",
    )

    assert answer == SERIES
    assert (usage.input_tokens, usage.output_tokens) == (100, 50)


async def test_an_invalid_answer_is_retried_with_the_error() -> None:
    models = ScriptedModels([INVALID, SERIES])

    assert await ask(models) == SERIES
    retry = models.calls[1]
    assert len(retry) == 3  # the question, the bad answer, and what was wrong with it
    assert "That answer was invalid" in str(retry[-1].content)


async def test_it_gives_up_after_two_retries() -> None:
    models = ScriptedModels([INVALID] * (MAX_RETRIES + 1))

    with pytest.raises(StructuredOutputError, match="after 3 tries"):
        await ask(models)
    assert len(models.calls) == MAX_RETRIES + 1


class BuiltChat:
    def with_structured_output(self, schema: type, **options: Any) -> str:
        return "structured"


def built_with(
    monkeypatch: pytest.MonkeyPatch, spec: str, *, think: bool, key: str = ""
) -> dict[str, Any]:
    """The options `structured` builds a chat model with, for a node configured as `spec`."""
    built: dict[str, Any] = {}

    def init_chat_model(model: str, *, model_provider: str, **options: Any) -> BuiltChat:
        built.update(model=model, provider=model_provider, **options)
        return BuiltChat()

    monkeypatch.setattr("graph.llm.init_chat_model", init_chat_model)
    ConfiguredModels(by_node={"node": spec}, anthropic_api_key=key).structured(
        "node", TopicAssessment, think=think
    )
    return built


def test_claude_gets_a_low_effort_instead_of_thinking_off_and_no_temperature(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Current Claude models always think and refuse temperature: effort is the control.
    built = built_with(monkeypatch, "anthropic:claude-opus-5-5", think=False, key="test-key")

    assert built == {
        "model": "claude-opus-5-5",
        "provider": "anthropic",
        "max_tokens": CLAUDE_MAX_TOKENS,
        "reasoning_effort": "low",
        "api_key": "test-key",
    }


def test_claude_thinking_keeps_the_models_own_effort_and_the_sdk_finds_the_key(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    built = built_with(monkeypatch, "anthropic:claude-opus-5-5", think=True)

    assert built == {"model": "claude-opus-5-5", "provider": "anthropic", "max_tokens": 16_000}


def test_ollama_keeps_temperature_zero_and_its_thinking_switch(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    built = built_with(monkeypatch, "ollama:qwen3:8b", think=False)

    assert built["model"] == "qwen3:8b" and built["temperature"] == 0
    assert built["reasoning"] is False


def test_a_real_claude_model_accepts_these_options() -> None:
    models = ConfiguredModels(
        by_node={"assess_topic": "anthropic:claude-opus-5-5"}, anthropic_api_key="test-key"
    )

    models.structured("assess_topic", TopicAssessment, think=False)  # builds, no request sent


def test_a_scene_writers_chat_model_streams_a_long_answer() -> None:
    models = ConfiguredModels(
        by_node={"write_scene": "anthropic:claude-opus-5-5"}, anthropic_api_key="test-key"
    )

    chat = models.chat("write_scene", think=True)  # builds, no request sent

    assert chat.max_tokens == LONG_ANSWER_TOKENS  # type: ignore[attr-defined]
    assert chat.streaming is True  # type: ignore[attr-defined]
