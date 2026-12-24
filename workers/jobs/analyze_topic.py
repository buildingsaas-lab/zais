"""Topic analysis: runs the topic graph (graph/graph.py) and saves its decision on the topic.

The graph's checkpoint `thread_id` is the job id. A job resumed after a pause or a crash carries
on from the graph's last finished node instead of starting over.
"""

from typing import Any, cast

from langchain_core.runnables import RunnableConfig

from api.db.models import Topic, TopicFormat
from api.schemas.jobs import job_event_adapter
from graph.graph import TopicGraph, build_topic_graph
from graph.schemas import TopicDecision, TopicInput
from graph.state import GraphContext, TopicState, TopicUpdate
from graph.tracing import run_name
from workers.budget import Usage
from workers.context import JobContext

# How far along the job is once each node has finished.
NODE_PROGRESS = {"assess_topic": 0.8, "decide_format": 1.0}


async def analyze_topic(ctx: JobContext) -> None:
    topic = await ctx.session.get(Topic, ctx.job.topic_id)
    if topic is None:
        raise LookupError(f"Topic {ctx.job.topic_id} not found")

    graph = build_topic_graph(ctx.services.checkpointer)
    config: RunnableConfig = {
        "configurable": {"thread_id": str(ctx.job.id)},
        "run_name": run_name(str(topic.id), None, "topic_graph"),
        "metadata": {"job_id": str(ctx.job.id), "topic_id": str(topic.id)},
    }
    saved = (await graph.aget_state(config)).values
    if not saved:  # a fresh job
        await _run(ctx, graph, config, _start(topic))
    elif "decision" not in saved:  # paused or stopped part-way: carry on from the checkpoint
        await _run(ctx, graph, config, None)
    # Otherwise the graph had already finished; only saving its decision is left.

    decision: TopicDecision = (await graph.aget_state(config)).values["decision"]
    topic.format = TopicFormat(decision.format)
    topic.decision = decision.model_dump(mode="json")
    await ctx.session.commit()


def _start(topic: Topic) -> TopicState:
    return {
        "topic": TopicInput(
            topic_id=str(topic.id),
            title=topic.title,
            brief=topic.brief,
            audience=topic.audience,
            target_minutes=topic.target_minutes,
        )
    }


async def _run(
    ctx: JobContext, graph: TopicGraph, config: RunnableConfig, inputs: TopicState | None
) -> None:
    """Forward each node's events, and charge each finished node's tokens to the job."""
    context = GraphContext(models=ctx.services.models)
    async for mode, data in graph.astream(
        inputs, config, context=context, stream_mode=["custom", "updates"]
    ):
        if mode == "custom":
            await ctx.send(job_event_adapter.validate_python(data))
        else:
            await _finished(ctx, cast(dict[str, Any], data))


async def _finished(ctx: JobContext, updates: dict[str, Any]) -> None:
    """One node finished: record the step and charge its tokens (which may pause the job)."""
    if updates.pop("__metadata__", {}).get("cached"):
        return  # a node that finished before a pause, replayed: already charged
    for node, update in cast(dict[str, TopicUpdate | None], updates).items():
        usage = (update or {}).get("usage")
        await ctx.checkpoint(
            node,
            NODE_PROGRESS[node],
            Usage(usage.model, usage.input_tokens, usage.output_tokens) if usage else None,
        )
