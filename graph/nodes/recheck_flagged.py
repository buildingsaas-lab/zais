"""Node: round 2 of the fact check, the last. Each flagged fact gets a fresh web search for its
own claim, and is checked again against the best passage found."""

from langgraph.runtime import Runtime

from api.schemas.jobs import LogEvent, StepEvent
from api.status import Status
from graph.nodes.checking import check_facts
from graph.nodes.fact_check import MAX_ROUNDS, flagged
from graph.state import GraphContext, TopicState, TopicUpdate

SOURCES_PER_CLAIM = 2


async def recheck_flagged(state: TopicState, runtime: Runtime[GraphContext]) -> TopicUpdate:
    facts, checks = state["facts"], list(state["checks"])
    topic_id = state["topic"].topic_id
    research = runtime.context.research
    send = runtime.stream_writer
    positions = flagged(state)
    send(LogEvent(title=f"Round {MAX_ROUNDS}: searching again for {len(positions)} flagged facts"))

    retry, retry_positions = [], []
    for i in positions:
        sources = await research.gather(topic_id, "web", facts[i].claim, SOURCES_PER_CLAIM)
        best = await research.passages([s.id for s in sources], facts[i].claim, k=1)
        if best:
            retry.append(facts[i].model_copy(update={"source_id": best[0].source_id}))
            retry_positions.append(i)

    rechecked, usage = await check_facts(
        retry,
        models=runtime.context.models,
        research=research,
        topic_id=topic_id,
        check_round=MAX_ROUNDS,
    )
    for i, check in zip(retry_positions, rechecked, strict=True):
        checks[i] = check
    fixed = sum(check.verdict == "supported" for check in rechecked)
    left = len(positions) - fixed
    note = (
        f"Round {MAX_ROUNDS} (last): {fixed} of {len(positions)} flagged facts now supported; "
        f"{left} still flagged"
    )
    send(LogEvent(title=note))
    send(StepEvent(step="fact_check", status=Status.DONE))
    return {"checks": checks, "fact_check_note": note, "usage": usage}
