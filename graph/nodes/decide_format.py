"""Node: single video or series, decided by the rubric (no LLM)."""

from langgraph.runtime import Runtime

from api.schemas.jobs import DecisionEvent, LogEvent, StepEvent
from api.status import Status
from graph.rubric import score_topic
from graph.state import GraphContext, TopicState, TopicUpdate


def decide_format(state: TopicState, runtime: Runtime[GraphContext]) -> TopicUpdate:
    decision = score_topic(state["assessment"], state["topic"].target_minutes)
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
    outcome = f"series of {decision.videos} videos" if decision.format == "series" else "one video"
    send(LogEvent(title=f"Decided: {outcome} (score {decision.total_score:.2f})"))
    return {"decision": decision, "usage": None}
