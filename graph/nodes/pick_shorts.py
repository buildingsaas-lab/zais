"""Node: pick the moments of a long video's first draft that work on their own as vertical shorts.

Runs once, after the first draft is checked, when the video asks for shorts. The job then makes a
short video of each, with its own script and review. A failed pick doesn't stop the long script:
it goes to review with a note.
"""

from collections.abc import Callable, Sequence

from langchain_core.messages import HumanMessage
from langgraph.runtime import Runtime

from api.schemas.jobs import LogEvent
from graph.llm import StructuredOutputError, ask_structured
from graph.prompts import load_prompt
from graph.schemas import MAX_SHORTS, ScriptScene, ShortIdea, ShortPlans
from graph.script_text import words
from graph.state import ScriptContext, ScriptState, ScriptUpdate
from graph.tracing import run_name

NODE = "pick_shorts"
PROMPT = load_prompt("pick_shorts", version=1)
THINK = True  # a judgement over the whole script, not a short classification
HOOK_WORDS = 20


def numbered(scenes: list[ScriptScene]) -> str:
    return "\n\n".join(
        f"{n}. [{scene.section}] {scene.title}: {scene.narration}"
        for n, scene in enumerate(scenes, start=1)
    )


def idea_problems(shorts: Sequence[ShortIdea]) -> list[str]:
    """Short hooks and no repeats, for picked moments and planned shorts alike."""
    problems = [
        f"short {n}'s hook is over {HOOK_WORDS} words"
        for n, short in enumerate(shorts, start=1)
        if words(short.hook) > HOOK_WORDS
    ]
    titles = [short.title.casefold() for short in shorts]
    if len(set(titles)) < len(titles):
        problems.append("two shorts have the same title: pick different ideas")
    return problems


def pick_rules(scenes: int) -> Callable[[ShortPlans], str | None]:
    """What the schema can't check: scene numbers that exist, short hooks, no repeats."""

    def check(plans: ShortPlans) -> str | None:
        problems = [
            f"short {n} names scene {unknown[0]}; the script has {scenes}"
            for n, short in enumerate(plans.shorts, start=1)
            if (unknown := sorted({s for s in short.scenes if not 1 <= s <= scenes}))
        ]
        return "; ".join(problems + idea_problems(plans.shorts)) or None

    return check


async def pick_shorts(state: ScriptState, runtime: Runtime[ScriptContext]) -> ScriptUpdate:
    video, scenes = state["video"], state["scenes"]
    models, send = runtime.context.models, runtime.stream_writer
    send(LogEvent(title=f"Picking up to {MAX_SHORTS} moments for shorts"))
    prompt = PROMPT.render(
        topic_title=video.topic_title,
        video_title=video.title,
        audience=video.audience,
        count=MAX_SHORTS,
        scenes=numbered(scenes),
    )
    try:
        plans, used = await ask_structured(
            models.structured(NODE, ShortPlans, think=THINK),
            ShortPlans,
            [HumanMessage(prompt)],
            model_name=models.model_name(NODE),
            run_name=run_name(video.topic_id, video.video_id, NODE),
            check=pick_rules(len(scenes)),
        )
    except StructuredOutputError as error:
        note = f"Couldn't pick shorts: {error}"
        send(LogEvent(title=note))
        return {"shorts": [], "review_note": note, "usage": [error.usage]}
    titles = "; ".join(short.title for short in plans.shorts)
    send(LogEvent(title=f"Picked {len(plans.shorts)} shorts", detail=titles))
    return {"shorts": plans.shorts, "usage": [used]}


def after_coverage(state: ScriptState) -> str:
    """Pick shorts once, after the first draft, if the video asks for them; then the review."""
    if state["video"].shorts and "shorts" not in state:
        return "pick_shorts"
    return "review_script"
