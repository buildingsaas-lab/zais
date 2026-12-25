"""Planning what each scene shows (graph/nodes/plan_visuals.py, docs/pipeline.md §6).

Runs after the voiceover when a script is approved, and again from the Render tab for scenes
whose narration changed. Only scenes with no plan, or a plan made from older narration, are
planned; a plan someone reviewed and saved is kept.
"""

from api.db.models import Scene, Topic, Video
from api.render import plan_state, scene_plan
from api.schemas.jobs import LogEvent
from api.status import Status
from api.voiceover import script_approved, video_scenes
from graph.nodes.plan_visuals import VisualInput, plan_visual
from graph.schemas import SceneClaim, SceneVisualPlan
from workers.budget import Usage
from workers.context import JobContext

DESIGNS = {
    "title": "Title card",
    "points": "Key points",
    "code": "Code, typed out",
    "code_focus": "Code with focus lines",
    "diff": "Code change",
    "flow": "Flowchart",
    "chart": "Chart",
}


async def plan_visuals(ctx: JobContext) -> None:
    video = await ctx.session.get(Video, ctx.job.video_id)
    if video is None:
        raise LookupError(f"Video {ctx.job.video_id} not found")
    topic = await ctx.session.get(Topic, video.topic_id)
    scenes = await video_scenes(ctx.session, video.id)
    if not script_approved(scenes):
        raise ValueError("Approve the script before planning its visuals")

    previous = "nothing (this is the first scene)"
    for number, scene in enumerate(scenes, start=1):
        if plan_state(scene) == "ready":
            await ctx.send(_log(number, scene, "Unchanged, kept", Status.DONE))
            usage = None
        else:
            visual = VisualInput(
                topic_id=str(video.topic_id),
                video_id=str(video.id),
                position=scene.position,
                topic_title=topic.title if topic else "",
                video_title=video.title,
                section=scene.section,
                title=scene.title,
                headline=scene.on_screen_text,
                narration=scene.narration,
                suggested=scene.visual.value,
                claims=[SceneClaim.model_validate(claim) for claim in scene.claims],
                previous=previous,
            )
            plan, tokens, note = await plan_visual(visual, ctx.services.models)
            scene.visual_plan = plan.model_dump(mode="json")
            scene.visual_hash = scene.narration_hash
            usage = Usage.total([tokens])
            status = Status.NEEDS_YOU if note else Status.DONE
            await ctx.send(_log(number, scene, note or DESIGNS[plan.design], status))
        previous = _described(scene_plan(scene))
        await ctx.checkpoint(f"scene_{number}", number / len(scenes), usage)


def _described(plan: SceneVisualPlan | None) -> str:
    return DESIGNS[plan.design].lower() if plan else "nothing planned"


def _log(number: int, scene: Scene, detail: str, status: Status) -> LogEvent:
    return LogEvent(title=f"Scene {number} · {scene.title}", detail=detail, status=status)
