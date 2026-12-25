"""Each scene design's markup and beats: what a template shows, and when, from the scene's plan
and the narration's word timings. Text is escaped here; templates add no text of their own."""

import difflib
import json
from dataclasses import dataclass, field
from html import escape
from pathlib import Path
from typing import Any

from graph.schemas import CodeLanguage, SceneVisualPlan
from render.flow_layout import NodeBox, Tip, layout_flow
from render.highlight import highlight_line
from render.timing import beats, find_beat
from voice.timestamps import WordTiming

TEMPLATES = Path(__file__).parent / "templates"
SCRAMBLE = "#%&*+=<>/?!01"
FILENAMES = {"python": "graph.py", "typescript": "app.ts", "bash": "terminal", "text": "notes.txt"}
TYPING_RATE = 38.0  # characters a second, at most
HEAD = 0.9  # seconds before a design's first beat: kicker and headline settle in
READ_TIME = 2.5  # seconds code stays as it is before a focus line steps forward


@dataclass(frozen=True)
class SceneInput:
    """One scene to render: its words in clip time and its saved visual plan."""

    id: str  # "s01", also its composition id
    section: str
    headline: str
    duration: float  # how long the scene's picture lasts
    words: list[WordTiming]
    plan: SceneVisualPlan
    sources: dict[str, str] = field(default_factory=dict)  # source_id -> title, for charts
    first: bool = False  # frame 0 of the video: shown finished, no entrance


@dataclass(frozen=True)
class SceneParts:
    template: str  # file in templates/
    markup: str
    beats: dict[str, Any]


def fill(template: str, **values: object) -> str:
    """Put values into a template's `{{name}}` slots; every slot must be filled."""
    text = (TEMPLATES / template).read_text()
    for name, value in values.items():
        slot = "{{" + name + "}}"
        if slot not in text:
            raise ValueError(f"{template} has no {slot}")
        text = text.replace(slot, str(value))
    if "{{" in text:
        start = text.index("{{")
        raise ValueError(f"{template} has an unfilled slot: {text[start : start + 20]}")
    return text


def script_json(data: object) -> str:
    """JSON that is safe inside a <script> tag."""
    return json.dumps(data, separators=(",", ":")).replace("</", "<\\/")


def scene_file(scene: SceneInput) -> str:
    parts = scene_parts(scene)
    return fill(
        parts.template,
        id=scene.id,
        duration=f"{scene.duration:.3f}",
        scale=f"{scene.plan.text_scale:.2f}",
        markup=parts.markup,
        beats=script_json({**parts.beats, "instant": scene.first}),
    )


def scene_parts(scene: SceneInput) -> SceneParts:
    design = scene.plan.design
    if design == "title":
        return title_parts(scene)
    if design == "points":
        return points_parts(scene)
    if design == "flow":
        return flow_parts(scene)
    if design == "chart":
        return chart_parts(scene)
    return code_parts(scene)


def _window(scene: SceneInput, share: float = 0.75) -> tuple[float, float]:
    """When a design's beats may fall: after the headline, before the scene's last quarter."""
    start = 0.05 if scene.first else HEAD
    return start, max(start + 0.5, scene.duration * share)


def _heading(scene: SceneInput) -> str:
    return (
        f'      <div class="kicker"><span class="pixel"></span>{escape(scene.section)}</div>\n'
        f'      <h2 class="headline">{escape(scene.headline)}</h2>'
    )


# ── title ────────────────────────────────────────────────────────────────────


def title_parts(scene: SceneInput) -> SceneParts:
    emphasis = scene.plan.emphasis.strip().lower()
    words_html = []
    for number, word in enumerate(scene.headline.split()):
        letters = "".join(_scrambled(char, number * 31 + at) for at, char in enumerate(word))
        is_accent = emphasis and word.strip(".,!?:;").lower() == emphasis
        rule = '<span class="rule" data-layout-allow-overflow></span>' if is_accent else ""
        accent_class = " accent" if is_accent else ""
        words_html.append(f'<span class="word{accent_class}">{letters}{rule}</span>')
    markup = (
        f'      <div id="{scene.id}-center">\n'
        f'        <div id="{scene.id}-barcode"></div>\n'
        f'        <div id="{scene.id}-section">{escape(scene.section)}</div>\n'
        f'        <h1 id="{scene.id}-title">{" ".join(words_html)}</h1>\n'
        f"      </div>"
    )
    start, end = _window(scene, 0.6)
    accent = find_beat(scene.words, emphasis, after=start) if emphasis else None
    return SceneParts("title.html", markup, {"accent": round(accent or start + 0.8, 3)})


def _scrambled(char: str, seed: int) -> str:
    glyphs = "".join(
        f'<span class="glyph">{escape(SCRAMBLE[(seed * 7 + k * 5) % len(SCRAMBLE)])}</span>'
        for k in range(2)
    )
    return f'<span class="ch"><span class="final">{escape(char)}</span>{glyphs}</span>'


# ── points ───────────────────────────────────────────────────────────────────


def points_parts(scene: SceneInput) -> SceneParts:
    items = "\n".join(
        f'        <li><span class="marker"></span><span>{escape(point)}</span></li>'
        for point in scene.plan.points
    )
    markup = f'{_heading(scene)}\n      <ul id="{scene.id}-list">\n{items}\n      </ul>'
    times = beats(scene.words, scene.plan.points, _window(scene))
    return SceneParts("points.html", markup, {"points": times})


# ── code, code_focus, diff ───────────────────────────────────────────────────


def code_parts(scene: SceneInput) -> SceneParts:
    plan = scene.plan
    mode = {"code": "type", "code_focus": "focus", "diff": "diff"}[plan.design]
    rows = _diff_rows(plan.code_before, plan.code) if mode == "diff" else _rows(plan.code)
    lines = [text for _, text in rows]
    body = "\n".join(
        _code_row(
            "" if mode == "diff" else str(number), text, change, plan.language, mode == "type"
        )
        for number, (change, text) in enumerate(rows, start=1)
    )
    markup = (
        f"{_heading(scene)}\n"
        f'      <div id="{scene.id}-editor">\n'
        f'        <div class="bar"><span class="dot"></span><span class="dot"></span>'
        f'<span class="dot"></span><span class="tab">{FILENAMES[plan.language]}</span></div>\n'
        f'        <div class="body">\n'
        f'          <div id="{scene.id}-band"></div><div id="{scene.id}-caret"></div>\n'
        f"{body}\n"
        f"        </div>\n"
        f"      </div>"
    )
    start, end = _window(scene)
    typing = start + 0.3
    characters = sum(len(line) for line in lines)
    typed = min(typing + characters / TYPING_RATE, typing + (end - typing) * 0.7)
    focus = [line for line in plan.focus if 1 <= line <= len(lines)] if mode != "diff" else []
    # Give the code time to be read before the first line steps forward.
    after = typed + READ_TIME if mode == "type" else start + READ_TIME
    focus_at = beats(scene.words, [lines[line - 1] for line in focus], (after, max(end, after)))
    data = {
        "mode": mode,
        "typing": round(typing, 3),
        "typed": round(typed, 3),
        "change": round(max(start + 1.2, scene.duration * 0.35), 3),
        "focus": focus,
        "focusAt": focus_at,
    }
    return SceneParts("code.html", markup, data)


def _rows(code: list[str]) -> list[tuple[str, str]]:
    return [("same", line) for line in code]


def _diff_rows(before: list[str], after: list[str]) -> list[tuple[str, str]]:
    """Every line of both versions in order: kept, removed or added."""
    rows: list[tuple[str, str]] = []
    matcher = difflib.SequenceMatcher(a=before, b=after, autojunk=False)
    for op, a1, a2, b1, b2 in matcher.get_opcodes():
        if op == "equal":
            rows += [("same", line) for line in before[a1:a2]]
            continue
        rows += [("removed", line) for line in before[a1:a2]]
        rows += [("added", line) for line in after[b1:b2]]
    return rows


def _code_row(number: str, text: str, change: str, language: CodeLanguage, typed: bool) -> str:
    """One line of code. A diff has no line numbers: they would change as lines fold away."""
    spans = []
    for token, kind in highlight_line(text, language):
        content = "".join(f"<i>{escape(c)}</i>" for c in token) if typed else escape(token)
        spans.append(content if kind == "space" else f'<span class="{kind}">{content}</span>')
    return (
        f'          <div class="row" data-change="{change}"><span class="no">{number}</span>'
        f'<code class="text">{"".join(spans)}</code></div>'
    )


# ── flow ─────────────────────────────────────────────────────────────────────


def flow_parts(scene: SceneInput) -> SceneParts:
    plan = scene.plan
    boxes, arrows = layout_flow(plan.nodes, plan.edges)
    nodes_html = "\n".join(
        f'      <div class="node" style="{_node_box(b)}"><span class="glow"></span>'
        f"{escape(b.label)}</div>"
        for b in boxes
    )
    paths, labels = [], []
    for number, arrow in enumerate(arrows):
        arrow_id = f"{scene.id}-a{number}"
        tip = _tip(arrow.tip_x, arrow.tip_y, arrow.tip)
        paths.append(
            f'        <path id="{arrow_id}" class="arrow" d="{arrow.path}" />'
            f'<polygon id="{arrow_id}-tip" class="tip" points="{tip}" />'
        )
        if arrow.label:
            labels.append(
                f'      <div id="{arrow_id}-label" class="edge-label" style="left: '
                f'{arrow.label_x:.0f}px; top: {arrow.label_y:.0f}px">{escape(arrow.label)}</div>'
            )
    markup = (
        f"{_heading(scene)}\n"
        f'      <svg width="1920" height="1080" viewBox="0 0 1920 1080">\n{chr(10).join(paths)}\n'
        f"      </svg>\n{nodes_html}\n{chr(10).join(labels)}"
    )
    shown = beats(scene.words, plan.nodes, _window(scene))
    arrow_beats = []
    for number, arrow in enumerate(arrows):
        if arrow.loop:  # a loop draws once both ends are on screen
            at = max(shown[arrow.source], shown[arrow.target]) + 0.5
        else:
            at = max(shown[arrow.target] - 0.35, shown[arrow.source] + 0.2)
        arrow_beats.append({"id": f"{scene.id}-a{number}", "at": round(at, 3)})
    active = [{"node": n, "at": round(at + 0.1, 3)} for n, at in enumerate(shown)]
    return SceneParts(
        "flow.html", markup, {"nodes": shown, "arrows": arrow_beats, "active": active}
    )


def _node_box(box: NodeBox) -> str:
    return _box(box.x - box.width / 2, box.y - box.height / 2, box.width, box.height)


def _box(left: float, top: float, width: float, height: float | None = None) -> str:
    """Inline position for an element laid out in Python."""
    size = f"; height: {height:.0f}px" if height is not None else ""
    return f"left: {left:.0f}px; top: {top:.0f}px; width: {width:.0f}px{size}"


def _tip(x: float, y: float, tip: Tip) -> str:
    """An arrowhead with its point at (x, y)."""
    if tip == "up":
        return f"{x:.0f},{y - 2:.0f} {x - 11:.0f},{y + 18:.0f} {x + 11:.0f},{y + 18:.0f}"
    if tip == "down":
        return f"{x:.0f},{y + 2:.0f} {x - 11:.0f},{y - 18:.0f} {x + 11:.0f},{y - 18:.0f}"
    return f"{x + 2:.0f},{y:.0f} {x - 18:.0f},{y - 11:.0f} {x - 18:.0f},{y + 11:.0f}"


# ── chart ────────────────────────────────────────────────────────────────────

CHART_LEFT, CHART_RIGHT, BASELINE, CHART_HEIGHT = 220, 1700, 760, 400


def chart_parts(scene: SceneInput) -> SceneParts:
    plan = scene.plan
    bars = plan.bars
    top = max((bar.value for bar in bars), default=1) or 1
    slot = (CHART_RIGHT - CHART_LEFT) / max(len(bars), 1)
    width = min(180, slot * 0.55)
    decimals = 0 if all(float(bar.value).is_integer() for bar in bars) else 1
    unit = f" {plan.unit}" if plan.unit else ""
    html = [f'      <div class="baseline" style="top: {BASELINE}px"></div>']
    for number, bar in enumerate(bars):
        height = max(CHART_HEIGHT * bar.value / top, 6)
        x = CHART_LEFT + slot * number + (slot - width) / 2
        value = f"{bar.value:.{decimals}f}{unit}"
        bar_box = _box(x, BASELINE - height, width, height)
        value_box = _box(x - 60, BASELINE - height - 56, width + 120)
        label_box = _box(x - 60, BASELINE + 18, width + 120)
        html += [
            f'      <div id="{scene.id}-bar-{number}" class="bar" style="{bar_box}"></div>',
            f'      <div id="{scene.id}-value-{number}" class="value" style="{value_box}">'
            f"{escape(value)}</div>",
            f'      <div id="{scene.id}-label-{number}" class="label" style="{label_box}">'
            f"{escape(bar.label)}</div>",
        ]
    titles = list(dict.fromkeys(scene.sources.get(bar.source_id, "") for bar in bars))
    if named := [title for title in titles if title]:
        html.append(f'      <div class="source">Source: {escape("; ".join(named))}</div>')
    markup = f"{_heading(scene)}\n" + "\n".join(html)
    times = beats(scene.words, [bar.label for bar in bars], _window(scene))
    data = [
        {"at": at, "value": bar.value, "decimals": decimals, "unit": unit}
        for at, bar in zip(times, bars, strict=True)
    ]
    return SceneParts("chart.html", markup, {"bars": data})
