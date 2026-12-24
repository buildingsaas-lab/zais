"""Node: the episode plan. The LLM turns the decision and the checked facts into each video's
title, outcomes and outline; the worker then creates the videos."""

import re
from collections.abc import Callable

from langchain_core.messages import HumanMessage
from langgraph.runtime import Runtime

from api.schemas.jobs import LogEvent, StepEvent
from api.status import Status
from graph.llm import ask_structured
from graph.prompts import load_prompt
from graph.schemas import EpisodePlan
from graph.state import GraphContext, TopicState, TopicUpdate
from graph.tracing import run_name

NODE = "plan_episodes"
PROMPT = load_prompt("plan_episodes", version=1)
THINK = False
MAX_FACTS_IN_PROMPT = 30


def supported_claims(state: TopicState) -> str:
    """The facts the fact check supported, as a list; flagged ones are left out of the plan."""
    pairs = zip(state.get("facts", []), state.get("checks", []), strict=True)
    claims = [fact.claim for fact, check in pairs if check.verdict == "supported"]
    return "\n".join(f"- {claim}" for claim in claims[:MAX_FACTS_IN_PROMPT]) or "(none)"


PART_NUMBER = re.compile(r"[\s:\-–—,]*\(?part\s*\d+\)?[\s:\-–—,]*", re.IGNORECASE)


def check_plan(count: int) -> Callable[[EpisodePlan], str | None]:
    """Rejects a plan with the wrong number of videos, or titles that differ only by "Part N"."""

    def check(plan: EpisodePlan) -> str | None:
        planned = len(plan.videos)
        if planned != count:
            return f"Plan exactly {count} videos, not {planned}."
        titles = {PART_NUMBER.sub(" ", video.title).strip().lower() for video in plan.videos}
        if len(titles) < count:
            return 'Give each video its own title saying what it covers, not "Part 1", "Part 2".'
        return None

    return check


async def plan_episodes(state: TopicState, runtime: Runtime[GraphContext]) -> TopicUpdate:
    topic, decision = state["topic"], state["decision"]
    models = runtime.context.models
    send = runtime.stream_writer
    send(StepEvent(step="plan", status=Status.RUNNING))

    prompt = PROMPT.render(
        title=topic.title,
        audience=topic.audience,
        target_minutes=topic.target_minutes,
        videos=decision.videos,
        summary=state["assessment"].summary,
        facts=supported_claims(state),
    )
    plan, usage = await ask_structured(
        models.structured(NODE, EpisodePlan, think=THINK),
        EpisodePlan,
        [HumanMessage(prompt)],
        model_name=models.model_name(NODE),
        run_name=run_name(topic.topic_id, None, NODE),
        check=check_plan(decision.videos),
    )
    send(LogEvent(title=f"Episode plan: {', '.join(video.title for video in plan.videos)}"))
    send(StepEvent(step="plan", status=Status.DONE))
    return {"episodes": plan, "usage": [usage]}
