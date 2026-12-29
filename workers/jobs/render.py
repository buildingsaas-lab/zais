"""Rendering a video (render/, docs/pipeline.md §7), with the render critic loop.

Each try: write the HyperFrames project, run its check, render, then check the file. Check errors
in a scene's file go back to the scene's writer, with the errors, and the scene as it comes back
is saved (so the fix stays); then the try repeats. Errors outside the scenes stop the loop. At
most 3 tries, and the reason the loop stopped is recorded. A composition rendered before is
reused, not rendered again. An uploaded logo whose file can't be downloaded is left out: the video
renders without it, the critic log says so, and the render shows as out of date.
"""

import asyncio
import shutil
from contextlib import suppress
from pathlib import Path

from sqlalchemy import select

from api.db.models import Render, Scene, Topic, Video
from api.logos import LOGO_KEY_PREFIX, chosen_logo, video_logo
from api.render import (
    MAX_TRIES,
    blockers,
    composition_key,
    composition_of,
    frame_of,
    output_settings,
    render_scenes,
    render_settings,
)
from api.schemas.jobs import LogEvent, RenderAttemptEvent
from api.status import Status
from api.voiceover import latest_clips, video_scenes, voice_settings
from render.checks import check_video
from render.composition import Composition, scene_id
from render.renderer import CheckReport, OutputSettings, Renderer, RenderError
from workers.budget import Usage
from workers.context import Cancelled, JobContext
from workers.jobs.scene_writing import (
    cleanup,
    save_stills,
    scene_job,
    write_scene,
    writer_label,
)

POLL_SECONDS = 3  # how often a running render looks for a cancel


class CriticStopped(Exception):
    """The critic loop stopped without a good video; the reason is on the render."""


class LogoUnavailable(Exception):
    """The video's uploaded logo couldn't be downloaded from the media store."""


async def render_video(ctx: JobContext) -> None:
    video = await ctx.session.get(Video, ctx.job.video_id)
    if video is None:
        raise LookupError(f"Video {ctx.job.video_id} not found")
    scenes = await video_scenes(ctx.session, video.id)
    composition, key = await _compose(ctx, video, scenes)
    render = Render(
        video_id=video.id,
        backend=render_settings(video).backend,
        composition_hash=key,
        attempt=0,
        status=Status.RUNNING,
        critic_log=[],
    )
    ctx.session.add(render)
    try:
        clips = await latest_clips(ctx.session, scenes)
        words = sum(len(clip.word_timings or []) for clip in clips.values())
        synced = f"{len(scenes)} clips, {words} words timed."
        await _note(ctx, render, Status.DONE, "Voice synced", synced)
        if earlier := await _done_render(ctx, key):
            await _reuse(ctx, render, earlier)
        else:
            await _critic_loop(ctx, video, scenes, render, composition)
    except (Cancelled, asyncio.CancelledError):
        await _stop(ctx, render, "Cancelled", note=False)
        raise
    except CriticStopped:
        raise
    except Exception as error:
        await _stop(ctx, render, f"Render failed: {error}")
        raise


async def _done_render(ctx: JobContext, key: str) -> Render | None:
    """A finished render of exactly this composition, if there is one."""
    found: Render | None = await ctx.session.scalar(
        select(Render)
        .where(Render.composition_hash == key, Render.status == Status.DONE)
        .where(Render.object_key.is_not(None))
        .order_by(Render.created_at.desc())
        .limit(1)
    )
    return found


async def _reuse(ctx: JobContext, render: Render, earlier: Render) -> None:
    await ctx.checkpoint("reused", 1.0)
    render.object_key, render.status = earlier.object_key, Status.DONE
    render.stop_reason = "reused"
    when = earlier.created_at.strftime("%d %b %H:%M")
    detail = f"Nothing changed since the render of {when}."
    await _note(ctx, render, Status.DONE, "Reused a render", detail)


async def _critic_loop(
    ctx: JobContext, video: Video, scenes: list[Scene], render: Render, composition: Composition
) -> None:
    """Check, fix and render, at most MAX_TRIES times."""
    folder = ctx.services.work_dir / str(video.id)
    with_logo = True
    try:
        downloaded = await _download(ctx, composition, folder / "media")
    except LogoUnavailable as missing:
        with_logo = False
        composition, render.composition_hash = await _compose(ctx, video, scenes, with_logo)
        detail = (
            f"Its file ({missing}) couldn't be downloaded, so this render has no logo. Upload the "
            "logo again, or pick another, then render again."
        )
        await _note(ctx, render, Status.NEEDS_YOU, "Logo skipped", detail)
        downloaded = await _download(ctx, composition, folder / "media")
    output = output_settings(render_settings(video), frame_of(video))
    for attempt in range(1, MAX_TRIES + 1):
        render.attempt = attempt
        await ctx.send(
            RenderAttemptEvent(scene_position=None, attempt=attempt, max_attempts=MAX_TRIES)
        )
        project = folder / "project"
        composition.write(project, downloaded)
        report = await ctx.services.renderer.check(project)
        await ctx.checkpoint(f"try_{attempt}_checked", 0.2)
        if not report.ok:
            if attempt == MAX_TRIES:
                await _stop(ctx, render, f"Stopped after {MAX_TRIES} tries: {_found(report)}")
            await _fix(ctx, video, scenes, render, report, attempt)
            composition, render.composition_hash = await _compose(ctx, video, scenes, with_logo)
            continue
        await _note(ctx, render, Status.RUNNING, f"Try {attempt} rendering", _warnings(report))
        await _render(ctx, ctx.services.renderer, project, folder / "video.mp4", output)
        await ctx.checkpoint(f"try_{attempt}_rendered", 0.85)
        await _passed(ctx, render, folder / "video.mp4", composition, output, attempt)
        shutil.rmtree(folder, ignore_errors=True)  # kept after a failure, to look into
        return


async def _compose(
    ctx: JobContext, video: Video, scenes: list[Scene], with_logo: bool = True
) -> tuple[Composition, str]:
    clips = await latest_clips(ctx.session, scenes)
    voice = voice_settings(video)
    ready = render_scenes(scenes, clips, voice)
    if ready is None:
        raise ValueError(blockers(scenes, clips, voice)[0])
    frame, settings = frame_of(video), render_settings(video)
    choice = await chosen_logo(ctx.session, settings) if with_logo else None
    logo = video_logo(choice, settings.logo_size)
    composition = composition_of(ready, voice, frame, logo)
    return composition, composition_key(composition, settings, frame)


async def _download(ctx: JobContext, composition: Composition, folder: Path) -> dict[str, Path]:
    """Each voice clip and the logo once, named by its media key (the same clip may serve two
    scenes)."""
    folder.mkdir(parents=True, exist_ok=True)
    files = {}
    for key in set(composition.media.values()):
        files[key] = folder / Path(key).name
        if files[key].exists():
            continue
        try:
            await ctx.services.media.get(key, files[key])
        except Exception as error:
            if key.startswith(LOGO_KEY_PREFIX):
                raise LogoUnavailable(key) from error
            raise
    return files


async def _fix(
    ctx: JobContext,
    video: Video,
    scenes: list[Scene],
    render: Render,
    report: CheckReport,
    attempt: int,
) -> None:
    """Send each scene's check errors back to its writer; stop if they aren't in a scene."""
    numbers = {scene_id(number): number for number in range(1, len(scenes) + 1)}
    named = sorted({error.scene for error in report.errors if error.scene in numbers})
    found = _found(report)
    if not named or any(error.scene not in numbers for error in report.errors):
        await _stop(
            ctx, render, f"Try {attempt}: the check found errors the critic can't fix. {found}"
        )
    if not ctx.services.scene_writers:
        await _stop(ctx, render, f"Try {attempt}: no scene writer to fix it. {found}")
    topic = await ctx.session.get(Topic, video.topic_id)
    clips = await latest_clips(ctx.session, scenes)
    gap = voice_settings(video).scene_gap_ms / 1000
    unavailable: dict[str, str] = {}
    fixed = []
    for sid in named:
        number = numbers[sid]
        scene = scenes[number - 1]
        errors = [f"{error.code}: {error.message}" for error in report.errors if error.scene == sid]
        job = scene_job(topic, video, scenes, number, clips[scene.id], gap, errors)
        folder = ctx.services.work_dir / "scenes" / str(video.id) / f"fix-{sid}"
        try:
            clip_file = folder / "clip.wav"
            folder.mkdir(parents=True, exist_ok=True)
            await ctx.services.media.get(clips[scene.id].object_key or "", clip_file)
            written = await write_scene(ctx.services, job, folder, clip_file, unavailable)
            with suppress(RenderError):  # the fix stands; the Render tab shows no stills for it
                await save_stills(ctx.services, job, written, folder, clip_file)
        finally:
            cleanup(folder)
        scene.visual_html, scene.visual_writer = written.html, written.writer
        scene.visual_summary = written.summary
        await ctx.checkpoint(f"try_{attempt}_fixed_{sid}", 0.2, Usage.by_model(written.usages))
        fixed.append(f"scene {number} by {writer_label(written.writer)}")
    detail = f"{found}. Rewritten: {', '.join(fixed)}."
    await _note(ctx, render, Status.NEEDS_YOU, f"Try {attempt} failed the check", detail)


async def _render(
    ctx: JobContext, renderer: Renderer, project: Path, output: Path, settings: OutputSettings
) -> None:
    """Render, looking for a cancel every few seconds: a long render stops when asked."""
    task = asyncio.create_task(renderer.render(project, output, settings))
    while not task.done():
        await asyncio.wait({task}, timeout=POLL_SECONDS)
        if not task.done() and await ctx.cancel_requested():
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)
            raise Cancelled
    await task


async def _passed(
    ctx: JobContext,
    render: Render,
    path: Path,
    composition: Composition,
    output: OutputSettings,
    attempt: int,
) -> None:
    problems = await check_video(path, composition.duration, output.size, output.fps)
    for problem in problems:
        await _note(ctx, render, Status.FAILED, problem.title, problem.detail)
    if problems:
        await _stop(ctx, render, f"Try {attempt}: the rendered file failed its checks.", note=False)
    key = f"renders/{render.composition_hash}.mp4"
    await ctx.services.media.put_file(key, path, "video/mp4")
    await ctx.checkpoint("stored", 1.0)
    render.object_key, render.status = key, Status.DONE
    render.stop_reason = f"passed on try {attempt}"
    detail = f"Length, picture, sound and frame 0 checked; {composition.duration / 60:.1f} min."
    await _note(ctx, render, Status.DONE, f"Try {attempt} passed", detail)


def _found(report: CheckReport) -> str:
    """The first few check errors, for the critic log."""
    return "; ".join(f"{error.code}: {error.message}" for error in report.errors[:3])


def _warnings(report: CheckReport) -> str:
    count = len(report.findings)
    return f"The check passed with {count} warning{'s' if count != 1 else ''}." if count else ""


async def _note(ctx: JobContext, render: Render, status: Status, title: str, detail: str) -> None:
    """One line of the critic log: sent live, and kept on the render."""
    entry = {"status": status.value, "title": title, "detail": detail}
    render.critic_log = [*render.critic_log, entry]  # a new list, so the JSON change is saved
    await ctx.session.commit()
    await ctx.send(LogEvent(title=title, detail=detail, status=status))


async def _stop(ctx: JobContext, render: Render, reason: str, note: bool = True) -> None:
    """Record why the loop stopped, then stop the job (a cancel stops it on its own)."""
    render.status, render.stop_reason = Status.FAILED, reason
    if note:
        await _note(ctx, render, Status.FAILED, "Render stopped", reason)
    await ctx.session.commit()
    if reason != "Cancelled":
        raise CriticStopped(reason)
