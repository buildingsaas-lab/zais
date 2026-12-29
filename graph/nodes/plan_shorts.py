"""Node: for a shorts-only topic, the ideas for up to 3 stand-alone shorts, from the checked facts.

It takes the place of the episode plan. The worker then makes a short video of each idea, with its
own script and review; there is no long video.
"""

from collections.abc import Callable

from langchain_core.messages import HumanMessage
from langgraph.runtime import Runtime

from api.schemas.jobs import LogEvent, StepEvent
from api.status import Status
from graph.llm import ask_structured
from graph.nodes.pick_shorts import idea_problems
from graph.nodes.plan_episodes import supported_claims
from graph.prompts import load_prompt
from graph.schemas import MAX_SHORTS, ShortIdeas
from graph.state import GraphContext, TopicState, TopicUpdate
from graph.tracing import run_name

NODE = "plan_shorts"
PROMPT = load_prompt("plan_shorts", version=1)
THINK = True  # a judgement over the whole research pack, like picking a long video's moments


def plan_rules() -> Callable[[ShortIdeas], str | None]:
    def check(plan: ShortIdeas) -> str | None:
        return "; ".join(idea_problems(plan.shorts)) or None

    return check


async def plan_shorts(state: TopicState, runtime: Runtime[GraphContext]) -> TopicUpdate:
    topic = state["topic"]
    models = runtime.context.models
    send = runtime.stream_writer
    send(StepEvent(step="plan", status=Status.RUNNING))
    prompt = PROMPT.render(
        title=topic.title,
        audience=topic.audience,
        brief=topic.brief or "(nothing more)",
        summary=state["assessment"].summary,
        count=MAX_SHORTS,
        facts=supported_claims(state),
    )
    plan, usage = await ask_structured(
        models.structured(NODE, ShortIdeas, think=THINK),
        ShortIdeas,
        [HumanMessage(prompt)],
        model_name=models.model_name(NODE),
        run_name=run_name(topic.topic_id, None, NODE),
        check=plan_rules(),
    )
    send(LogEvent(title=f"Shorts plan: {', '.join(short.title for short in plan.shorts)}"))
    send(StepEvent(step="plan", status=Status.DONE))
    return {"short_ideas": plan.shorts, "usage": [usage]}


def plan_step(state: TopicState) -> str:
    """The last step: shorts for a shorts-only topic, else the episode plan."""
    return "plan_shorts" if state["topic"].shorts_only else "plan_episodes"
