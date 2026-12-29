"""Node: single video or series, decided by the rubric (no LLM); or shorts, when the person asked
for shorts only (no rubric)."""

from langgraph.runtime import Runtime

from api.schemas.jobs import DecisionEvent, LogEvent, StepEvent
from api.status import Status
from graph.rubric import score_topic
from graph.schemas import MAX_SHORTS, TopicDecision
from graph.state import GraphContext, TopicState, TopicUpdate

SHORTS_REASON = (
    f"You asked for shorts only: up to {MAX_SHORTS} stand-alone 9:16 shorts, each under a minute."
)


def decide_format(state: TopicState, runtime: Runtime[GraphContext]) -> TopicUpdate:
    topic = state["topic"]
    if topic.shorts_only:
        decision = TopicDecision(
            format="shorts", videos=MAX_SHORTS, reason=SHORTS_REASON, total_score=0, signals=[]
        )
    else:
        decision = score_topic(state["assessment"], topic.target_minutes)
    send = runtime.stream_writer
    send(
        DecisionEvent(
            format=decision.format,
            videos=decision.videos,
            reason=decision.reason,
            signals=decision.signals,
        )
    )
    send(StepEvent(step="analyze", status=Status.DONE))
    if decision.format == "shorts":
        send(LogEvent(title=f"Shorts only: up to {decision.videos}"))
        return {"decision": decision}
    outcome = f"series of {decision.videos} videos" if decision.format == "series" else "one video"
    send(LogEvent(title=f"Decided: {outcome} (score {decision.total_score:.2f})"))
    return {"decision": decision}
