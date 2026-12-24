"""Node: the LLM reads the topic and scores it against the rubric's criteria.

It never sees the target length, so its runtime estimate isn't anchored to it; the rubric
compares the two afterwards.
"""

from langchain_core.messages import HumanMessage
from langgraph.runtime import Runtime

from api.schemas.jobs import LogEvent, StepEvent
from api.status import Status
from graph.llm import ask_structured
from graph.prompts import load_prompt
from graph.schemas import TopicAssessment
from graph.state import GraphContext, TopicState, TopicUpdate
from graph.tracing import run_name

NODE = "assess_topic"
PROMPT = load_prompt("analyze_topic", version=1)
THINK = False  # short classification: thinking adds time, not quality (CLAUDE.md)


async def assess_topic(state: TopicState, runtime: Runtime[GraphContext]) -> TopicUpdate:
    topic = state["topic"]
    models = runtime.context.models
    model_name = models.model_name(NODE)
    send = runtime.stream_writer
    send(StepEvent(step="analyze", status=Status.RUNNING))
    send(LogEvent(title=f"Assessing scope, prerequisites and runtime with {model_name}"))

    prompt = PROMPT.render(
        title=topic.title,
        brief=topic.brief or "none",
        audience=topic.audience,
    )
    assessment, usage = await ask_structured(
        models.structured(NODE, TopicAssessment, think=THINK),
        TopicAssessment,
        [HumanMessage(prompt)],
        model_name=model_name,
        run_name=run_name(topic.topic_id, None, NODE),
    )
    send(
        LogEvent(
            title=f"Assessed: {assessment.breadth.label.lower()} topic, "
            f"~{assessment.estimated_minutes} min of material",
            detail=assessment.summary,
        )
    )
    return {"assessment": assessment, "usage": [usage]}
