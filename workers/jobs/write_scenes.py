"""Writing each scene's HyperFrames file (render/writer.py, docs/pipeline.md §6).

Started from the Render tab, never on its own: it uses Claude. Scenes whose file is missing or
was written for another narration or clip are written; so is a scene asked for again (the job's
`rewrite` param), changed as its note says. Three scenes are written at a time, each in its own
folder; only this coroutine touches the database, saving each scene as it finishes.
"""

import asyncio
from pathlib import Path

from api.db.models import Clip, Scene, Topic, Video
from api.render import scene_keys, visual_state
from api.schemas.jobs import LogEvent
from api.voiceover import latest_clips, script_approved, video_scenes, voice_settings
from render.renderer import RenderError
from workers.budget import Usage
from workers.context import Cancelled, JobContext
from workers.jobs.scene_writing import (
    SceneJob,
    Written,
    cleanup,
    log_detail,
    save_stills,
    scene_job,
    write_scene,
    writer_label,
)

AT_ONCE = 3  # scenes written at a time: what a Claude plan and one machine's browsers can take
POLL_SECONDS = 3  # how often the job looks for a cancel while scenes are being written


async def write_scenes(ctx: JobContext) -> None:
    video = await ctx.session.get(Video, ctx.job.video_id)
    if video is None:
        raise LookupError(f"Video {ctx.job.video_id} not found")
    topic = await ctx.session.get(Topic, video.topic_id)
    scenes = await video_scenes(ctx.session, video.id)
    if not script_approved(scenes):
        raise ValueError("Approve the script before writing its scenes")
    clips = await latest_clips(ctx.session, scenes)
    voice = voice_settings(video)
    keys = scene_keys(scenes, clips, voice)
    rewrite = set(ctx.job.params.get("rewrite", []))
    todo = [
        (number, scene)
        for number, scene in enumerate(scenes, start=1)
        if keys[scene.id]
        and (visual_state(scene, keys[scene.id]) != "ready" or str(scene.id) in rewrite)
    ]
    if not todo:
        await ctx.send(LogEvent(title="Nothing to write", detail="Every scene is current."))
        return

    unavailable = await _unavailable(ctx)
    gap = voice.scene_gap_ms / 1000
    jobs = {
        scene.id: scene_job(
            topic, video, scenes, number, clips[scene.id], gap, _change(scene, rewrite)
        )
        for number, scene in todo
    }
    folder = ctx.services.work_dir / "scenes" / str(video.id)
    gate = asyncio.Semaphore(AT_ONCE)

    async def write(job: SceneJob) -> tuple[SceneJob, Written]:
        async with gate:
            here = folder / job.brief.id
            try:
                clip_file = await _download(ctx, clips[job.scene.id], here)
                written = await write_scene(ctx.services, job, here, clip_file, unavailable)
                try:
                    await save_stills(ctx.services, job, written, here, clip_file)
                except RenderError as error:  # the scene is fine; only its stills are missing
                    written.warnings.append(f"No stills: {error}")
                return job, written
            finally:
                cleanup(here)

    tasks = {asyncio.create_task(write(job)) for job in jobs.values()}
    done_count = 0
    try:
        pending = tasks
        while pending:
            finished, pending = await asyncio.wait(
                pending, timeout=POLL_SECONDS, return_when=asyncio.FIRST_COMPLETED
            )
            if not finished and await ctx.cancel_requested():
                raise Cancelled
            for task in finished:
                job, written = task.result()
                done_count += 1
                await _save(ctx, job, written, keys[job.scene.id])
                await ctx.checkpoint(
                    f"scene_{job.number}", done_count / len(tasks), Usage.by_model(written.usages)
                )
    finally:
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        cleanup(folder)


async def _unavailable(ctx: JobContext) -> dict[str, str]:
    """Writers that can't write now, and why: they are skipped for the whole job."""
    unavailable = {}
    for writer in ctx.services.scene_writers:
        if reason := await writer.available():
            unavailable[writer.name] = reason
            await ctx.send(LogEvent(title=f"{writer_label(writer.name)} skipped", detail=reason))
    return unavailable


def _change(scene: Scene, rewrite: set[str]) -> list[str]:
    """For a scene asked for again with a note: change the scene as it is. Without a note it is
    written afresh."""
    if str(scene.id) in rewrite and scene.visual_note:
        return [f"The creator asks: {scene.visual_note}"]
    return []


async def _download(ctx: JobContext, clip: Clip, folder: Path) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / "clip.wav"
    if clip.object_key is None:
        raise ValueError("The scene's clip isn't stored")
    await ctx.services.media.get(clip.object_key, path)
    return path


async def _save(ctx: JobContext, job: SceneJob, written: Written, key: str | None) -> None:
    scene = job.scene
    scene.visual_html = written.html
    scene.visual_key = key or ""
    scene.visual_writer = written.writer
    scene.visual_summary = written.summary
    if str(scene.id) in ctx.job.params.get("rewrite", []):
        rest = [i for i in ctx.job.params["rewrite"] if i != str(scene.id)]
        ctx.job.params = {**ctx.job.params, "rewrite": rest}  # a resumed job doesn't redo it
    await ctx.session.commit()
    title = f"Scene {job.number} · {scene.title}"
    await ctx.send(LogEvent(title=title, detail=log_detail(written), status=written.status))
