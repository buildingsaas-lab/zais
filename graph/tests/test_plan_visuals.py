"""Planning a scene's visuals with a scripted model: designs keep their own fields, chart values
need a fact that states them, and a scene with no valid plan falls back to a title card."""

import pytest

from graph.nodes.plan_visuals import (
    VisualInput,
    allowed_designs,
    numbers,
    plan_problems,
    plan_visual,
)
from graph.schemas import ChartBar, DraftBar, DraftVisual, SceneClaim, SceneVisualPlan
from graph.tests.fakes import ScriptedModels

pytestmark = pytest.mark.anyio

CLAIMS = [
    SceneClaim(text="Interrupts pause a graph until it is resumed.", source_id="docs"),
    SceneClaim(text="Resuming took 40 ms against 900 ms for a fresh run.", source_id="bench"),
]


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


def scene(headline: str = "Pause the graph", suggested: str = "chart") -> VisualInput:
    return VisualInput(
        topic_id="t",
        video_id="v",
        position=3,
        topic_title="LangGraph",
        video_title="Pausing a graph",
        section="How it works",
        title="Resume is cheap",
        headline=headline,
        narration="Resuming took 40 milliseconds, against 900 for a fresh run.",
        suggested=suggested,
        claims=CLAIMS,
    )


def chart(*values: float) -> DraftVisual:
    bars = [DraftBar(label=f"Bar {v:g}", value=v, fact=2) for v in values]
    return DraftVisual(design="chart", unit="ms", bars=bars)


async def test_a_chart_keeps_its_bars_and_cites_their_sources() -> None:
    models = ScriptedModels([chart(40, 900)])

    plan, usage, note = await plan_visual(scene(), models)

    assert note == "" and usage.input_tokens == 100
    assert [(bar.value, bar.source_id) for bar in plan.bars] == [(40, "bench"), (900, "bench")]
    assert plan.unit == "ms"


async def test_a_number_no_fact_states_is_sent_back() -> None:
    models = ScriptedModels([chart(40, 1200), chart(40, 900)])

    plan, _, _ = await plan_visual(scene(), models)

    assert [bar.value for bar in plan.bars] == [40, 900]
    assert "1200, a number [F2] doesn't state" in str(models.calls[1][-1].content)


async def test_fields_the_design_does_not_use_are_cleared() -> None:
    models = ScriptedModels(
        [DraftVisual(design="title", emphasis="pause", points=["stray", "points"], code=["x"])]
    )

    plan, _, _ = await plan_visual(scene(suggested="title_card"), models)

    assert (plan.design, plan.emphasis, plan.points, plan.code) == ("title", "pause", [], [])


async def test_a_code_scene_shows_code_not_a_title_card() -> None:
    code = DraftVisual(design="code", code=["answer = interrupt(draft)"])
    models = ScriptedModels([DraftVisual(design="title", emphasis="pause"), code])

    plan, _, _ = await plan_visual(scene(suggested="code"), models)

    assert plan.code == ["answer = interrupt(draft)"]
    assert "must be one of: code, code_focus, diff" in str(models.calls[1][-1].content)
    assert "flow:" not in str(models.calls[0][0].content), "only the scene's designs are offered"


def test_a_chart_needs_numbers_in_the_facts() -> None:
    assert allowed_designs("chart", CLAIMS) == ("chart",)
    assert allowed_designs("chart", CLAIMS[:1]) == ("points",)
    assert allowed_designs("diagram", CLAIMS) == ("flow",)


def test_digits_in_a_name_are_not_numbers() -> None:
    # Claude charted "langgraph4j = 4" when the 4 in the name counted as a stated number.
    assert numbers("The langgraph4j project runs on qwen3") == set()
    assert numbers("GPT-4 took 10ms over 1,200 calls, 2.5 each") == {4, 10, 1200, 2.5}
    named = [SceneClaim(text="The langgraph4j project has examples.", source_id="repo")]
    assert allowed_designs("chart", named) == ("points",)


async def test_no_valid_plan_falls_back_to_a_title_card() -> None:
    models = ScriptedModels([DraftVisual(design="points", points=["only one"])] * 3)

    plan, usage, note = await plan_visual(scene(), models)

    assert plan == SceneVisualPlan(design="title")
    assert usage.input_tokens == 300  # all three tries are paid for
    assert note.startswith("Shown as a title card")


def test_an_edited_plan_is_held_to_the_same_rules() -> None:
    good = SceneVisualPlan(
        design="chart",
        bars=[
            ChartBar(label="Resume", value=40, source_id="bench"),
            ChartBar(label="Fresh run", value=900, source_id="bench"),
        ],
    )
    made_up = good.model_copy(
        update={"bars": [good.bars[0], ChartBar(label="Fresh run", value=950, source_id="bench")]}
    )

    assert plan_problems(good, "Resume is cheap", CLAIMS) is None
    assert "950, a number [F2] doesn't state" in str(plan_problems(made_up, "x", CLAIMS))
    title = SceneVisualPlan(design="title", emphasis="fast")
    assert "not a word of the headline" in str(plan_problems(title, "Pause the graph", CLAIMS))
