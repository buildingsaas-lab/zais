"""Topic analysis: runs the topic graph (graph/graph.py) and saves what it found on the topic.

The graph's checkpoint `thread_id` is the job id. A job resumed after a pause or a crash carries
on from the graph's last finished node instead of starting over.
"""

from dataclasses import dataclass, field
from typing import Any, cast

from langchain_core.runnables import RunnableConfig

from api.db.models import Topic
from api.schemas.jobs import ResearchTotalsEvent, job_event_adapter
from graph.graph import TopicGraph, build_topic_graph
from graph.schemas import TopicInput
from graph.state import GraphContext, TopicState, TopicUpdate
from graph.tracing import run_name
from workers.budget import Usage
from workers.context import JobContext
from workers.jobs.topic_results import save_results

# How far along the job is once each node has finished. Research workers share the stretch from
# RESEARCH_START to RESEARCH_END, each moving it on by its share.
NODE_PROGRESS = {
    "assess_topic": 0.15,
    "decide_format": 0.2,
    "plan_research": 0.25,
    "fact_check": 0.85,
    "recheck_flagged": 0.92,
    "plan_episodes": 1.0,
}
RESEARCH_START, RESEARCH_END = 0.25, 0.7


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
    elif "episodes" not in saved:  # paused or stopped part-way: carry on from the checkpoint
        # (Not `state.next`: a job stopped mid-stream can leave it empty with work still to do.)
        await _run(ctx, graph, config, None)
    # Otherwise the graph had already finished; only saving its results is left.

    values = cast(TopicState, (await graph.aget_state(config)).values)
    await save_results(ctx.session, topic, values)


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


@dataclass
class Research:
    """Running totals while the research workers finish, for progress and the totals card."""

    workers: int = 0
    finished: int = 0
    facts: int = 0
    sources: set[str] = field(default_factory=set)

    def progress(self) -> float:
        share = self.finished / self.workers if self.workers else 1
        return RESEARCH_START + (RESEARCH_END - RESEARCH_START) * share


async def _run(
    ctx: JobContext, graph: TopicGraph, config: RunnableConfig, inputs: TopicState | None
) -> None:
    """Forward each node's events, and charge each finished node's tokens to the job."""
    context = GraphContext(models=ctx.services.models, research=ctx.services.research)
    research = Research()
    async for mode, data in graph.astream(
        inputs, config, context=context, stream_mode=["custom", "updates"]
    ):
        if mode == "custom":
            await ctx.send(job_event_adapter.validate_python(data))
        else:
            await _finished(ctx, research, cast(dict[str, Any], data))


async def _finished(ctx: JobContext, research: Research, updates: dict[str, Any]) -> None:
    """A node finished: record the step and charge its tokens (which may pause the job).
    A node replayed on resume (`cached`) was charged before the pause; it only counts."""
    cached = updates.pop("__metadata__", {}).get("cached", False)
    for node, update in cast(dict[str, TopicUpdate | None], updates).items():
        update = update or {}
        if node == "plan_research":
            research.workers = len(update["research_plan"].questions)
        if node == "research_worker":
            research.finished += 1
            research.facts += len(update.get("facts", []))
            research.sources |= set(update.get("source_ids", []))
            totals = ResearchTotalsEvent(sources=len(research.sources), facts=research.facts)
            await ctx.send(totals)
        if not cached:
            progress = research.progress() if node == "research_worker" else NODE_PROGRESS[node]
            await ctx.checkpoint(node, progress, _usage(update))


def _usage(update: TopicUpdate) -> Usage | None:
    """All the tokens a node used (some nodes make several LLM calls)."""
    usages = update.get("usage", [])
    if not usages:
        return None
    return Usage(
        usages[0].model,
        sum(u.input_tokens for u in usages),
        sum(u.output_tokens for u in usages),
    )
