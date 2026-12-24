import pytest
from langchain_core.messages import HumanMessage

from graph.llm import MAX_RETRIES, StructuredOutputError, ask_structured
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
