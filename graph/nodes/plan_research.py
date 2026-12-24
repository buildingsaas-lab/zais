"""Node: the LLM writes the research questions, at most one per kind of research worker."""

from langchain_core.messages import HumanMessage
from langgraph.runtime import Runtime
from langgraph.types import Send

from api.schemas.jobs import LogEvent, ResearchWorkerEvent, StepEvent
from api.status import Status
from graph.llm import ask_structured
from graph.nodes.research_worker import WORKER_NAMES
from graph.prompts import load_prompt
from graph.schemas import ResearchPlan
from graph.state import GraphContext, TopicState, TopicUpdate
from graph.tracing import run_name

NODE = "plan_research"
PROMPT = load_prompt("plan_research", version=1)
THINK = False


def one_question_per_kind(plan: ResearchPlan) -> str | None:
    kinds = [question.kind for question in plan.questions]
    repeated = sorted({kind for kind in kinds if kinds.count(kind) > 1})
    return (
        f"Ask at most one question per kind; repeated: {', '.join(repeated)}." if repeated else None
    )


async def plan_research(state: TopicState, runtime: Runtime[GraphContext]) -> TopicUpdate:
    topic = state["topic"]
    models = runtime.context.models
    send = runtime.stream_writer
    send(StepEvent(step="research", status=Status.RUNNING))

    prompt = PROMPT.render(
        title=topic.title,
        brief=topic.brief or "none",
        audience=topic.audience,
        summary=state["assessment"].summary,
    )
    plan, usage = await ask_structured(
        models.structured(NODE, ResearchPlan, think=THINK),
        ResearchPlan,
        [HumanMessage(prompt)],
        model_name=models.model_name(NODE),
        run_name=run_name(topic.topic_id, None, NODE),
        check=one_question_per_kind,
    )
    for question in plan.questions:
        send(
            ResearchWorkerEvent(
                name=WORKER_NAMES[question.kind],
                status=Status.NOT_STARTED,
                progress=0,
                note="Queued",
            )
        )
    send(LogEvent(title=f"Planned {len(plan.questions)} research questions"))
    return {"research_plan": plan, "usage": [usage]}


def send_to_workers(state: TopicState) -> list[Send]:
    """Fan out: one research worker per question, all running at once."""
    return [
        Send("research_worker", {"topic": state["topic"], "question": question})
        for question in state["research_plan"].questions
    ]
