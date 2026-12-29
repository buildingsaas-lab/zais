"""Writing a video's script: runs the script graph (graph/script_graph.py) until it waits for
review, saves the scenes, and pauses the job. The reviewer's answer queues the job again; once
approved, the voiceover job is queued. A long video asked for shorts gets them made when its first
draft is written: each picked moment becomes a short video, whose own script job is queued.

The graph's checkpoint `thread_id` is the job id, so the answer resumes the same graph.
"""

import hashlib
from typing import Any, cast

from langchain_core.runnables import RunnableConfig
from langgraph.types import Command, StateSnapshot
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from api.db.models import Fact, JobKind, Scene, SceneVisual, Topic, Verdict, Video, VideoFormat
from api.jobs import latest_video_job
from api.schemas.jobs import LogEvent, job_event_adapter
from api.status import Status
from api.voiceover import is_busy
from graph.nodes.write_script import SHORT_SECTION
from graph.schemas import (
    ReviewDecision,
    SceneClaim,
    ScriptFact,
    ScriptScene,
    ShortIdea,
    ShortPlan,
    VideoInput,
)
from graph.script_graph import ScriptGraph, build_script_graph
from graph.state import ScriptContext, ScriptState
from graph.tracing import run_name
from voice.style import load_style_guide
from workers.budget import Usage
from workers.context import JobContext, NeedsReview

# How far along the job is once each node has finished.
NODE_PROGRESS = {
    "write_script": 0.8,
    "check_coverage": 0.9,
    "pick_shorts": 0.95,
    "review_script": 1.0,
}


async def write_script(ctx: JobContext) -> None:
    video = await ctx.session.get(Video, ctx.job.video_id)
    if video is None:
        raise LookupError(f"Video {ctx.job.video_id} not found")
    graph = build_script_graph(ctx.services.checkpointer)
    config: RunnableConfig = {
        "configurable": {"thread_id": str(ctx.job.id)},
        "run_name": run_name(str(video.topic_id), str(video.id), "script_graph"),
        "metadata": {"job_id": str(ctx.job.id), "video_id": str(video.id)},
    }

    state = await graph.aget_state(config)
    if not state.values:  # a fresh job
        await _run(ctx, graph, config, await _start(ctx.session, video, ctx.job.params))
    elif _waiting_for_review(state):  # the reviewer answered
        answer = ctx.job.params.get("review")
        if answer is None:
            raise NeedsReview
        decision = ReviewDecision(**answer, scenes=await _scenes(ctx.session, video))
        await _run(ctx, graph, config, Command(resume=decision.model_dump(mode="json")))
    elif not state.values.get("approved"):  # paused or stopped part-way
        await _run(ctx, graph, config, None)

    state = await graph.aget_state(config)
    ctx.job.params = {key: value for key, value in ctx.job.params.items() if key != "review"}
    if _waiting_for_review(state):
        await _save_scenes(ctx.session, video, state.values["scenes"])
        await _add_shorts(ctx, video, state.values.get("shorts", []), state.values["scenes"])
        ctx.job.params = {
            **ctx.job.params,
            "revisions": state.values.get("revisions", 0),
            "review_note": state.values.get("review_note"),
        }
        await ctx.session.commit()
        raise NeedsReview
    await _approve(ctx.session, video)
    if not is_busy(await latest_video_job(ctx.session, video.id, JobKind.VOICEOVER)):
        await ctx.start_next(JobKind.VOICEOVER)  # approved: the voiceover comes next


def _waiting_for_review(state: StateSnapshot) -> bool:
    return any(task.interrupts for task in state.tasks)


async def _start(session: AsyncSession, video: Video, params: dict[str, Any]) -> ScriptState:
    topic = await session.get(Topic, video.topic_id)
    if topic is None or not video.plan:
        raise ValueError("This video has no episode plan to write from")
    parent = await session.get(Video, video.parent_id) if video.parent_id else None
    short = video.plan.get("short")
    facts = await session.scalars(
        select(Fact)
        .where(
            Fact.topic_id == topic.id,
            Fact.verdict == Verdict.SUPPORTED,
            Fact.source_id.is_not(None),
        )
        .order_by(Fact.position)
    )
    return {
        "video": VideoInput(
            topic_id=str(topic.id),
            video_id=str(video.id),
            topic_title=topic.title,
            title=parent.title if parent else video.title,  # a short names its long video, if any
            audience=topic.audience,
            target_minutes=topic.target_minutes,
            outcomes=video.plan["outcomes"],
            outline=video.plan["outline"],
            format=video.format.value,
            shorts=bool(params.get("shorts")) and video.format == VideoFormat.LONG,
            short=ShortIdea.model_validate(short) if short else None,
            stand_alone=video.format == VideoFormat.SHORT and parent is None,
            excerpt=video.plan.get("excerpt", []),
        ),
        "facts": [ScriptFact(claim=f.claim, source_id=str(f.source_id)) for f in facts],
    }


async def _run(ctx: JobContext, graph: ScriptGraph, config: RunnableConfig, inputs: Any) -> None:
    """Forward each node's events, and charge each finished node's tokens to the job."""
    context = ScriptContext(models=ctx.services.models, style_guide=load_style_guide())
    async for mode, data in graph.astream(
        inputs, config, context=context, stream_mode=["custom", "updates"]
    ):
        if mode == "custom":
            await ctx.send(job_event_adapter.validate_python(data))
            continue
        updates = cast(dict[str, Any], data)
        if updates.pop("__metadata__", {}).get("cached"):
            continue  # finished before a pause: already charged
        for node, update in updates.items():
            if node in NODE_PROGRESS:  # not "__interrupt__"
                usage = Usage.by_model((update or {}).get("usage", []))
                await ctx.checkpoint(node, NODE_PROGRESS[node], usage)


async def _scenes(session: AsyncSession, video: Video) -> list[ScriptScene]:
    """The script as the reviewer left it, edits included."""
    scenes = await session.scalars(
        select(Scene).where(Scene.video_id == video.id).order_by(Scene.position)
    )
    return [
        ScriptScene(
            section=scene.section,
            title=scene.title,
            narration=scene.narration,
            on_screen_text=scene.on_screen_text,
            visual=scene.visual.value,
            claims=[SceneClaim.model_validate(claim) for claim in scene.claims],
            flagged_sentences=list(scene.flagged_sentences),
        )
        for scene in scenes
    ]


def narration_hash(narration: str) -> str:
    return hashlib.sha256(narration.encode()).hexdigest()


async def _save_scenes(session: AsyncSession, video: Video, scenes: list[ScriptScene]) -> None:
    """A new draft (first or revised) replaces the video's scenes, waiting for review."""
    await session.execute(delete(Scene).where(Scene.video_id == video.id))
    for position, scene in enumerate(scenes, start=1):
        session.add(
            Scene(
                video_id=video.id,
                position=position,
                section=scene.section,
                title=scene.title,
                narration=scene.narration,
                narration_hash=narration_hash(scene.narration),
                on_screen_text=scene.on_screen_text,
                visual=SceneVisual(scene.visual),
                claims=[claim.model_dump() for claim in scene.claims],
                flagged_sentences=scene.flagged_sentences,
                status=Status.NEEDS_YOU,
            )
        )


async def _add_shorts(
    ctx: JobContext, video: Video, plans: list[ShortPlan], scenes: list[ScriptScene]
) -> None:
    """Each picked moment becomes a short video, with the narration it comes from, and its own
    script job. Once per long video: shorts it has already are kept."""
    if not plans or video.format == VideoFormat.SHORT:
        return
    if await ctx.session.scalar(select(func.count()).where(Video.parent_id == video.id)):
        return
    shorts = [
        Video(
            topic_id=video.topic_id,
            parent_id=video.id,
            format=VideoFormat.SHORT,
            episode=number,
            title=plan.title,
            plan={
                "outcomes": [plan.idea],
                "outline": [SHORT_SECTION],
                "short": plan.model_dump(mode="json"),
                "excerpt": [scenes[n - 1].narration for n in plan.scenes if 0 < n <= len(scenes)],
            },
        )
        for number, plan in enumerate(plans, start=1)
    ]
    ctx.session.add_all(shorts)
    await ctx.session.commit()
    for short in shorts:
        await ctx.start(JobKind.WRITE_SCRIPT, short.id)
    titles = "; ".join(short.title for short in shorts)
    await ctx.send(
        LogEvent(title=f"{len(shorts)} shorts queued: their scripts come next", detail=titles)
    )


async def _approve(session: AsyncSession, video: Video) -> None:
    """Approved: the scenes (already saved with the reviewer's edits) are done."""
    for scene in await session.scalars(select(Scene).where(Scene.video_id == video.id)):
        scene.status = Status.DONE
    await session.commit()
