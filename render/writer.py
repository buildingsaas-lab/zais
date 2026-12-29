"""Scene writers: a model writes each scene's HyperFrames file from its narration and word timings
(docs/pipeline.md §6). Zais gives it the frame (brand, captions, timing) and checks what comes
back; the model designs the scene.

Two writers sit behind one interface: Claude Code on the signed-in plan
(render/claude_code_writer.py) and a chat model through the API (render/model_writer.py). The job
tries them in order.
"""

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Protocol

from graph.prompts import load_prompt
from graph.schemas import TokenUsage
from render.frame import LANDSCAPE, Frame
from render.theme import Theme
from voice.timestamps import WordTiming

MAX_LINES = 600  # the prompt asks for 450; past this a scene is too big to review or fix
# Moments a writer (and the Render tab) looks at, as shares of the scene's length.
LOOK_AT = (0.12, 0.38, 0.62, 0.88)
STILLS_AT = (0.2, 0.5, 0.8)

FORBIDDEN = {
    r"Math\.random": "Math.random makes every render different; use a seeded function",
    r"\bnew\s+Date\b|\bDate\.now\b": "Date makes the scene depend on when it renders",
    r"\bset(?:Timeout|Interval)\b|requestAnimationFrame": "timers don't follow the timeline",
    r"repeat\s*:\s*-1": "repeat: -1 never ends; repeat a fixed number of times",
    r"\bfetch\s*\(|XMLHttpRequest|\bimport\s*\(": "a scene loads nothing over the network",
    r"<script[^>]*\bsrc=|<link\b|@import": "a scene loads no other files",
    r"""(?:src|href)\s*=\s*["']?https?:|url\(\s*["']?https?:""": "a scene links to nothing outside",
    r"<(?:img|video|audio|iframe)\b": "a scene draws with HTML, CSS and SVG only",
}
RAW_COLOUR = re.compile(
    r"#[0-9a-fA-F]{3}(?:[0-9a-fA-F]{3})?(?:[0-9a-fA-F]{2})?\b|\b(?:rgba?|hsla?)\("
)


@dataclass(frozen=True)
class SceneBrief:
    """Everything a writer is told about one scene. Times are scene time (0 = its first frame)."""

    id: str  # "s03": the scene's composition id and file name
    number: int
    count: int
    topic_title: str
    video_title: str
    section: str
    headline: str
    previous: str  # the headline before, "" for the first scene
    next: str  # the headline after, "" for the last
    suggested: str  # the visual the script writer asked for
    narration: str
    facts: list[str]
    words: list[WordTiming]
    duration: float
    note: str = ""  # the creator's direction for this scene
    run_name: str = "write_scene"  # the trace's name: {topic_id}/{video_id}/write_scene
    frame: Frame = LANDSCAPE  # a short's scenes are 9:16


@dataclass(frozen=True)
class WrittenScene:
    html: str
    summary: str  # one sentence: what the scene shows
    usage: TokenUsage
    seconds: float
    list_price_usd: float = 0.0  # what the tokens cost at API prices, when billed to a plan


class WriterUnavailable(Exception):
    """The writer can't write anything now (not signed in, out of usage, no key): the job stops
    asking it and tries the next one."""


class WriterFailed(Exception):
    """The writer couldn't write this scene; the next writer may."""


class SceneWriter(Protocol):
    name: str  # `provider:model`, e.g. "claude-code:claude-opus-5-5"

    async def available(self) -> str | None:
        """None when it can write, else why not, in words for the critic log."""
        ...

    async def write(self, brief: SceneBrief, project: Path, change: list[str]) -> WrittenScene:
        """Write compositions/{brief.id}.html in `project`, a one-scene HyperFrames project. With
        `change` (check errors, the creator's note) the file there is changed, not replaced."""
        ...


@dataclass(frozen=True)
class SceneCheck:
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


def check_scene(html: str, sid: str) -> SceneCheck:
    """The scene contract (graph/prompts/write_scene), checked before HyperFrames sees the file."""
    errors = []
    text = html.strip()
    if not (text.startswith("<template") and text.endswith("</template>")):
        errors.append("The file must be one <template> element and nothing else.")
    if len(re.findall(rf'data-composition-id="{sid}"', html)) != 1:
        errors.append(f'The root needs data-composition-id="{sid}", once.')
    wrap = re.search(rf'<div\b[^>]*\bid="{sid}-wrap"[^>]*>', html)
    if wrap is None or "clip" not in wrap.group(0) or 'data-start="0"' not in wrap.group(0):
        errors.append(f'One wrapper: <div id="{sid}-wrap" class="clip" data-start="0" ...>.')
    if len(re.findall(r'class="[^"]*\bclip\b', html)) != 1:
        errors.append(f"Only {sid}-wrap may have class clip.")
    if not re.search(rf"""window\.__timelines\[\s*["']{sid}["']\s*\]\s*=""", html):
        errors.append(f'Register the timeline: window.__timelines["{sid}"] = tl.')
    for pattern, why in FORBIDDEN.items():
        if re.search(pattern, html):
            errors.append(f"{why.capitalize()}.")
    stray = sorted(
        {
            i
            for i in re.findall(r'(?<![\w-])id="([^"]+)"', html)
            if i != "root" and not i.startswith(f"{sid}-")
        }
    )
    if stray:
        errors.append(f"Prefix every id with {sid}-: {', '.join(stray[:5])}.")
    if (lines := html.count("\n") + 1) > MAX_LINES:
        errors.append(f"The file has {lines} lines; keep it under 450.")
    warnings = []
    if colours := len(RAW_COLOUR.findall(_without_comments(html))):
        warnings.append(
            f"{colours} raw colour{'s' if colours != 1 else ''} instead of the brand variables"
        )
    if allowed := len(re.findall(r"data-layout-allow-", html)):
        warnings.append(
            f"{allowed} element{'s' if allowed != 1 else ''} left out of the layout check"
        )
    return SceneCheck(errors=errors, warnings=warnings)


def _without_comments(html: str) -> str:
    return re.sub(r"<!--.*?-->|/\*.*?\*/", "", html, flags=re.S)


def scene_rules(theme: Theme, frame: Frame = LANDSCAPE) -> str:
    """The system prompt every scene of a video shares, so the API can cache it across them."""
    return load_prompt("write_scene", 2).render(
        brand=theme.described(),
        frame=frame.described(),
        width=str(frame.width),
        height=str(frame.height),
        heading=frame.heading(),
        stage_top=str(frame.stage_top),
    )


def brief_text(brief: SceneBrief) -> str:
    facts = "\n".join(f"- {fact}" for fact in brief.facts) or "(none)"
    words = ", ".join(f"{word.word}@{word.start:.2f}" for word in brief.words) or "(silent)"
    return load_prompt("scene_brief", 1).render(
        video_title=brief.video_title,
        topic_title=brief.topic_title,
        number=brief.number,
        count=brief.count,
        section=brief.section,
        headline=brief.headline,
        previous=f'"{brief.previous}"' if brief.previous else "none (this opens the video)",
        next=f'"{brief.next}"' if brief.next else "none (this ends the video)",
        suggested=brief.suggested,
        id=brief.id,
        duration=f"{brief.duration:.3f}",
        narration=brief.narration,
        facts=facts,
        words=words,
        note=brief.note.strip() or "none",
    )


def task_text(brief: SceneBrief, change: list[str]) -> str:
    """What to do this time: write the scene, or change the one there."""
    if not change:
        return (
            f"Write the scene: compositions/{brief.id}.html holds a placeholder; replace all of it."
        )
    asked = "\n".join(f"- {item}" for item in change)
    return (
        f"compositions/{brief.id}.html is this scene as written before. Change it, keeping what "
        f"works, so that:\n{asked}"
    )


def moments(duration: float, shares: tuple[float, ...]) -> list[float]:
    return [round(duration * share, 2) for share in shares]
