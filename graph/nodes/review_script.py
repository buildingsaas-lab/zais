"""Node: pause for the person to review the script (`interrupt`). They approve it, or ask for
changes, at most MAX_REVISIONS times; their edits come back with the answer."""

from langgraph.runtime import Runtime
from langgraph.types import interrupt

from api.schemas.jobs import LogEvent
from graph.schemas import ReviewDecision
from graph.state import ScriptContext, ScriptState, ScriptUpdate

MAX_REVISIONS = 2


async def review_script(state: ScriptState, runtime: Runtime[ScriptContext]) -> ScriptUpdate:
    revisions = state.get("revisions", 0)
    decision = ReviewDecision.model_validate(interrupt({"revisions": revisions}))
    send = runtime.stream_writer
    if decision.action == "approve":
        send(LogEvent(title="Script approved"))
        return {"scenes": decision.scenes, "approved": True}
    if revisions >= MAX_REVISIONS:
        note = f"Changes already requested {MAX_REVISIONS} times (the limit): edit or approve"
        send(LogEvent(title=note))
        return {"scenes": decision.scenes, "review_note": note}
    send(LogEvent(title=f"Changes requested: {decision.note}"))
    return {"scenes": decision.scenes, "changes": decision.note, "revisions": revisions + 1}


def after_review(state: ScriptState) -> str:
    """Approved: done. Changes requested: write again. Otherwise ask for a review again."""
    if state.get("approved"):
        return "done"
    return "write_script" if state.get("changes") else "review_script"
