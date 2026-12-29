"""Writing one scene's file (docs/pipeline.md §6), shared by the write_scenes job and the render
critic: each writer in turn, its file checked, the errors sent back to it once; the title card
when no writer can. Scenes are written in their own one-scene project, so the writer sees its
voice and captions with times from 0.
"""

import shutil
from collections.abc import Sequence
from dataclasses import dataclass, field, replace
from pathlib import Path

from api.db.models import Clip, Scene, Topic, Video
from api.render import frame_of, still_keys
from api.status import Status
from graph.schemas import SceneClaim, TokenUsage
from render.composition import (
    VideoScene,
    compose_scene,
    replace_times,
    scene_id,
    scene_placement,
)
from render.frame import Frame
from render.renderer import Renderer
from render.stills import scene_stills
from render.theme import BUILDING_SAAS
from render.title_card import WRITER as TITLE_CARD
from render.title_card import title_card
from render.writer import (
    SceneBrief,
    WriterFailed,
    WriterUnavailable,
    check_scene,
)
from voice.timestamps import WordTiming
from workers.context import Services

FIX_ROUNDS = 1  # after a writer's first try, how many times its check errors go back to it
LABELS = {"claude-code": "Claude Code", "anthropic": "Claude API", "ollama": "Local model"}


@dataclass
class Written:
    """A scene's new file, who wrote it, and what writing it took."""

    html: str
    writer: str  # `provider:model`, or "title_card"
    summary: str
    usages: list[TokenUsage] = field(default_factory=list)
    list_price_usd: float = 0.0  # Claude Code's tokens at API prices, though billed to a plan
    minutes: float = 0.0
    tries: list[str] = field(default_factory=list)  # what went wrong on the way, in words
    warnings: list[str] = field(default_factory=list)

    @property
    def status(self) -> Status:
        return Status.NEEDS_YOU if self.writer == TITLE_CARD else Status.DONE


@dataclass(frozen=True)
class SceneJob:
    """One scene to write: its brief, and the scenes around it for its place in the video."""

    scene: Scene
    brief: SceneBrief
    video: list[VideoScene]  # every scene, for the placement; this one's html is its start
    number: int
    gap: float
    change: list[str]  # check errors or the creator's note; empty means write it fresh


def writer_label(name: str) -> str:
    provider, _, model = name.partition(":")
    return f"{LABELS.get(provider, provider)} ({model})" if model else LABELS.get(name, name)


def scene_job(
    topic: Topic | None,
    video: Video,
    scenes: Sequence[Scene],
    number: int,
    clip: Clip,
    gap: float,
    change: list[str],
) -> SceneJob:
    """Scene `number` to write: its brief (words in scene time, its neighbours) and the video
    around it. With `change` the writer starts from the scene as it is; else from a title card."""
    scene = scenes[number - 1]
    words = [WordTiming.model_validate(timing) for timing in clip.word_timings or []]
    # Only a scene's own clip decides its length and where its voice starts.
    timeline = [
        VideoScene(s.section, s.on_screen_text, html="", audio_key="", clip_duration=1.0)
        for s in scenes
    ]
    timeline[number - 1] = VideoScene(
        section=scene.section,
        headline=scene.on_screen_text,
        html="",
        audio_key=clip.object_key or "",
        clip_duration=clip.duration or 0.0,
        words=words,
    )
    place = scene_placement(timeline, number, gap)
    frame = frame_of(video)
    start = scene.visual_html if change and scene.visual_html else None
    timeline[number - 1] = replace(
        timeline[number - 1], html=start or placeholder(scene, number, place.length, frame)
    )
    brief = SceneBrief(
        id=scene_id(number),
        number=number,
        count=len(scenes),
        topic_title=topic.title if topic else "",
        video_title=video.title,
        section=scene.section,
        headline=scene.on_screen_text,
        previous=scenes[number - 2].on_screen_text if number > 1 else "",
        next=scenes[number].on_screen_text if number < len(scenes) else "",
        suggested=scene.visual.value,
        narration=scene.narration,
        facts=[SceneClaim.model_validate(claim).text for claim in scene.claims],
        words=[replace_times(word, place.voice_start - place.start) for word in words],
        duration=round(place.length, 3),
        note=scene.visual_note,
        run_name=f"{video.topic_id}/{video.id}/write_scene",
        frame=frame,
    )
    return SceneJob(scene, brief, timeline, number, gap, change if start else [])


def placeholder(scene: Scene, number: int, duration: float, frame: Frame) -> str:
    """The title card a scene shows until it is written, and keeps if no writer can."""
    sid, first = scene_id(number), number == 1
    return title_card(sid, scene.section, scene.on_screen_text, duration, first, frame)


async def write_scene(
    services: Services,
    job: SceneJob,
    folder: Path,
    clip_file: Path,
    unavailable: dict[str, str],
) -> Written:
    """Write the scene: each writer that is still available, in order, until one passes the
    checks. `unavailable` is shared by a job's scenes: a writer that can't write is asked once."""
    project = folder / "project"
    tries: list[str] = []
    usages: list[TokenUsage] = []
    list_price = minutes = 0.0
    for writer in services.scene_writers:
        if writer.name in unavailable:
            continue
        _write_project(job, project, clip_file)
        asked = list(job.change)
        for _ in range(1 + FIX_ROUNDS):
            label = writer_label(writer.name)
            try:
                written = await writer.write(job.brief, project, asked)
            except WriterUnavailable as error:
                unavailable[writer.name] = str(error)
                tries.append(f"{label} can't write: {error}")
                break
            except WriterFailed as error:
                tries.append(f"{label}: {error}")
                break
            usages.append(written.usage)
            list_price += written.list_price_usd
            minutes += written.seconds / 60
            errors, warnings = await _problems(
                services.renderer, project, job.brief.id, written.html
            )
            if not errors:
                return Written(
                    html=written.html,
                    writer=writer.name,
                    summary=written.summary,
                    usages=usages,
                    list_price_usd=list_price,
                    minutes=minutes,
                    tries=tries,
                    warnings=warnings,
                )
            tries.append(f"{label}'s scene failed the check: {errors[0]}")
            asked = errors  # sent back to the same writer
    return Written(
        html=placeholder(job.scene, job.number, job.brief.duration, job.brief.frame),
        writer=TITLE_CARD,
        summary="The title card: no writer could write this scene.",
        usages=usages,
        list_price_usd=list_price,
        minutes=minutes,
        tries=tries or ["No scene writer is set up."],
    )


async def save_stills(
    services: Services, job: SceneJob, written: Written, folder: Path, clip_file: Path
) -> None:
    """Stills of the scene as written, stored under its file's content."""
    project = folder / "stills-project"
    video = list(job.video)
    video[job.number - 1] = replace(video[job.number - 1], html=written.html)
    compose_scene(video, job.number, BUILDING_SAAS, job.gap, job.brief.frame).write(
        project, {video[job.number - 1].audio_key: clip_file}
    )
    stills = await scene_stills(services.renderer, project, job.brief.duration, folder / "stills")
    for key, still in zip(still_keys(written.html), stills, strict=True):
        await services.media.put_file(key, still, "image/jpeg")


def log_detail(written: Written) -> str:
    """The scene's line in the job log: who wrote it, how long it took, what it would cost."""
    parts = []
    if written.writer == TITLE_CARD:
        parts.append("Showing its title card")
    else:
        parts.append(f"{writer_label(written.writer)}, {written.minutes:.1f} min")
    if written.list_price_usd:
        parts.append(f"${written.list_price_usd:.2f} at API prices, on your plan")
    parts += written.tries + written.warnings
    return ". ".join(parts) + "."


def _write_project(job: SceneJob, project: Path, clip_file: Path) -> None:
    """The one-scene project, with the scene's file as the writer starts from it."""
    compose_scene(job.video, job.number, BUILDING_SAAS, job.gap, job.brief.frame).write(
        project, {job.video[job.number - 1].audio_key: clip_file}
    )


async def _problems(
    renderer: Renderer, project: Path, sid: str, html: str
) -> tuple[list[str], list[str]]:
    """Errors a writer must fix, and warnings for the log: the scene contract, then HyperFrames'
    own check (only what it finds in this scene's file)."""
    scene = check_scene(html, sid)
    if scene.errors:
        return scene.errors, scene.warnings
    report = await renderer.check(project)
    errors = [f"{f.code}: {f.message}" for f in report.errors if f.scene == sid]
    return errors, scene.warnings


def cleanup(folder: Path) -> None:
    shutil.rmtree(folder, ignore_errors=True)
