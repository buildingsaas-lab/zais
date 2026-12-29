"""Node: round 1 of the fact check. Every fact is judged against its own source."""

from langgraph.runtime import Runtime

from api.schemas.jobs import LogEvent, StepEvent
from api.status import Status
from graph.nodes.checking import check_facts
from graph.nodes.plan_shorts import plan_step
from graph.state import GraphContext, TopicState, TopicUpdate

# The fact check runs at most this many rounds: round 1 here, round 2 in recheck_flagged.
MAX_ROUNDS = 2


def flagged(state: TopicState) -> list[int]:
    """Positions of the facts whose verdict isn't `supported`."""
    return [i for i, check in enumerate(state.get("checks", [])) if check.verdict != "supported"]


async def fact_check(state: TopicState, runtime: Runtime[GraphContext]) -> TopicUpdate:
    facts = state.get("facts", [])
    send = runtime.stream_writer
    send(StepEvent(step="research", status=Status.DONE))
    send(StepEvent(step="fact_check", status=Status.RUNNING))
    send(LogEvent(title=f"Checking {len(facts)} facts against their sources"))

    checks, usage = await check_facts(
        facts,
        models=runtime.context.models,
        research=runtime.context.research,
        topic_id=state["topic"].topic_id,
        check_round=1,
    )
    supported = sum(check.verdict == "supported" for check in checks)
    send(LogEvent(title=f"Round 1: {supported} of {len(facts)} facts supported by their source"))
    update: TopicUpdate = {"checks": checks, "usage": usage}
    if supported == len(facts):
        note = f"All {len(facts)} facts supported in round 1" if facts else "No facts to check"
        send(StepEvent(step="fact_check", status=Status.DONE))
        update["fact_check_note"] = note
    return update


def after_fact_check(state: TopicState) -> str:
    """Flagged facts get a second round; otherwise go straight to the plan (episodes, or shorts
    for a shorts-only topic)."""
    return "recheck_flagged" if flagged(state) else plan_step(state)
