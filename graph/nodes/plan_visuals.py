"""Node: plan what one scene shows: a design (title, points, code, flow, chart…) and its content.

The visual the script writer suggested decides which designs the scene may use (a code scene
shows code); the LLM picks among those and fills the content. The templates in render/ do the
layout and motion. A plan that still breaks the rules after retries falls back to a title card,
so one scene can't stop a video.
"""

import re
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from functools import partial

from langchain_core.messages import HumanMessage

from graph.llm import Models, StructuredOutputError, ask_structured
from graph.prompts import load_prompt
from graph.schemas import (
    CODE_LINE_CHARS,
    CODE_LINES,
    NODE_CHARS,
    POINT_CHARS,
    ChartBar,
    DraftBar,
    DraftVisual,
    SceneClaim,
    SceneDesign,
    SceneVisualPlan,
    TokenUsage,
)
from graph.tracing import run_name

NODE = "plan_visuals"
PROMPT = load_prompt("plan_visuals", version=1)
THINK = False  # short structured answers; thinking on isn't measured yet (docs/pipeline.md §6)
# The designs a scene may use, by the visual the script writer suggested (a SceneVisual). Left
# to choose freely, the small local model picks title cards; this keeps code scenes as code.
SUGGESTED_DESIGNS: dict[str, tuple[SceneDesign, ...]] = {
    "title_card": ("title",),
    "code": ("code", "code_focus", "diff"),
    "diagram": ("flow",),
    "chart": ("chart",),
    "screen": ("points", "title"),  # no screen recordings yet
}
# How the prompt describes each design.
CATALOGUE: dict[SceneDesign, str] = {
    "title": "title: the headline, big. Fill `emphasis` with the one headline word that matters"
    " most, copied exactly from the headline.",
    "points": f"points: 2 to 4 short lines, in the order the narration says them. Each line at"
    f" most {POINT_CHARS} characters, a phrase, not a sentence.",
    "code": f"code: code that types itself out. 2 to {CODE_LINES} lines, each at most"
    f" {CODE_LINE_CHARS} characters (break a longer line in two). Optionally `focus`: up to 3"
    " line numbers (1 for the first line) the narration talks about, in order.",
    "code_focus": "code_focus: code shown at once, then a band moves to each `focus` line. Same"
    " limits as code; `focus` needs 1 to 3 line numbers, in the order the narration explains them.",
    "diff": f"diff: a change to code. `code_before` is the code before, `code` the code after;"
    f" each 1 to {CODE_LINES} lines of at most {CODE_LINE_CHARS} characters.",
    "flow": f"flow: a flowchart of 2 to 6 steps. `nodes` are the step labels (at most"
    f" {NODE_CHARS} characters each), in the order things happen; `edges` are arrows by node"
    " number (1 for the first node), with an optional short label. An arrow back to an earlier"
    " node is a loop.",
    "chart": "chart: 2 to 6 bars. Each bar has a `label` (at most 18 characters), a `value` and"
    " the number of the fact (3 for [F3]) that states that exact number. `unit` names what the"
    " values count.",
}
# What each design fills in; the rest is cleared, so a plan holds only what it shows.
FIELDS = {
    "title": {"emphasis"},
    "points": {"points"},
    "code": {"language", "code", "focus"},
    "code_focus": {"language", "code", "focus"},
    "diff": {"language", "code", "code_before"},
    "flow": {"nodes", "edges"},
    "chart": {"bars", "unit"},
}


@dataclass(frozen=True)
class VisualInput:
    """The scene to plan, with its approved narration and the facts it states."""

    topic_id: str
    video_id: str
    position: int
    topic_title: str
    video_title: str
    section: str
    title: str
    headline: str
    narration: str
    suggested: str  # what the script writer asked for: a graph.schemas.SceneVisual
    claims: list[SceneClaim]
    previous: str = "nothing (this is the first scene)"


# A number in prose: not the digits inside a name like "langgraph4j" or "qwen3".
NUMBER = re.compile(r"(?<![A-Za-z_])\d[\d,]*(?:\.\d+)?")


def numbers(text: str) -> set[float]:
    """The numbers written in `text`: "1,200" and "1200" are the same number."""
    return {float(found.replace(",", "")) for found in NUMBER.findall(text)}


def allowed_designs(suggested: str, claims: list[SceneClaim]) -> tuple[SceneDesign, ...]:
    """The designs a scene may use. A chart needs numbers in the facts; without, it's points."""
    designs = SUGGESTED_DESIGNS.get(suggested, ("points", "title"))
    if designs == ("chart",) and not any(numbers(claim.text) for claim in claims):
        return ("points",)
    return designs


def visual_rules(
    headline: str, claims: list[SceneClaim], allowed: Sequence[SceneDesign] | None = None
) -> Callable[[DraftVisual], str | None]:
    """What the schema can't check: the design suits the scene, it has its content, and it fits
    the frame. `allowed` is None for a plan someone edited: they may pick any design."""
    checks: dict[str, Callable[[DraftVisual], list[str]]] = {
        "title": partial(_title, headline=headline),
        "points": _points,
        "code": _code,
        "code_focus": _code,
        "diff": _code,
        "flow": _flow,
        "chart": partial(_chart, claims=claims),
    }

    def check(plan: DraftVisual) -> str | None:
        if allowed is not None and plan.design not in allowed:
            return f"this scene's design must be one of: {', '.join(allowed)}"
        return "; ".join(checks[plan.design](plan)) or None

    return check


def _title(plan: DraftVisual, headline: str) -> list[str]:
    words = [word.strip(".,!?:;").lower() for word in headline.split()]
    if plan.emphasis and plan.emphasis.lower() not in words:
        return [f'emphasis "{plan.emphasis}" is not a word of the headline']
    return []


def _points(plan: DraftVisual) -> list[str]:
    problems = (
        [] if 2 <= len(plan.points) <= 4 else [f"points needs 2 to 4, got {len(plan.points)}"]
    )
    long = [point for point in plan.points if len(point) > POINT_CHARS]
    return problems + [f'point "{point[:30]}…" is over {POINT_CHARS} characters' for point in long]


def _code(plan: DraftVisual) -> list[str]:
    versions = (
        {"code": plan.code, "code_before": plan.code_before}
        if plan.design == "diff"
        else {"code": plan.code}
    )
    problems = []
    for name, lines in versions.items():
        if not 1 <= len(lines) <= CODE_LINES:
            problems.append(f"{name} needs 1 to {CODE_LINES} lines, got {len(lines)}")
        if long := [n for n, line in enumerate(lines, start=1) if len(line) > CODE_LINE_CHARS]:
            length = len(lines[long[0] - 1])
            problems.append(
                f"{name} line {long[0]} has {length} characters, over {CODE_LINE_CHARS}:"
                " break it over two lines"
            )
    if plan.design == "diff" and plan.code == plan.code_before:
        problems.append("diff: code and code_before are the same")
    if plan.design == "code_focus" and not plan.focus:
        problems.append("code_focus needs 1 to 3 focus lines")
    if outside := [line for line in plan.focus if not 1 <= line <= len(plan.code)]:
        problems.append(f"focus line {outside[0]} is not a line of the code")
    return problems


def _flow(plan: DraftVisual) -> list[str]:
    count = len(plan.nodes)
    problems = [] if 2 <= count <= 6 else [f"flow needs 2 to 6 nodes, got {count}"]
    long = [node for node in plan.nodes if len(node) > NODE_CHARS]
    problems += [
        f'node "{node}" has {len(node)} characters, over {NODE_CHARS}: shorten it' for node in long
    ]
    for edge in plan.edges:
        if edge.source == edge.target or max(edge.source, edge.target) > count:
            problems.append(f"edge {edge.source}→{edge.target} doesn't join two of the nodes")
    return problems


def _chart(plan: DraftVisual, claims: list[SceneClaim]) -> list[str]:
    """Every value must be a number its cited fact states: no number without a source."""
    problems = (
        [] if 2 <= len(plan.bars) <= 6 else [f"chart needs 2 to 6 bars, got {len(plan.bars)}"]
    )
    for bar in plan.bars:
        if bar.fact > len(claims):
            problems.append(f"bar {bar.label} cites [F{bar.fact}]; there are {len(claims)} facts")
        elif bar.value not in numbers(claims[bar.fact - 1].text):
            problems.append(
                f"bar {bar.label} is {bar.value:g}, a number [F{bar.fact}] doesn't state"
            )
    return problems


def to_plan(draft: DraftVisual, claims: list[SceneClaim]) -> SceneVisualPlan:
    """The saved plan: only the design's own fields, chart bars pointing at their sources."""
    kept = FIELDS[draft.design]
    values = {name: getattr(draft, name) for name in kept if name != "bars"}
    bars = [
        ChartBar(label=bar.label, value=bar.value, source_id=claims[bar.fact - 1].source_id)
        for bar in draft.bars
    ]
    return SceneVisualPlan(design=draft.design, bars=bars if "bars" in kept else [], **values)


def plan_problems(plan: SceneVisualPlan, headline: str, claims: list[SceneClaim]) -> str | None:
    """The same rules for a plan someone edited: a chart value must still be a number its
    source's fact states."""
    bars = [
        DraftBar(label=bar.label, value=bar.value, fact=_fact_for(bar, claims)) for bar in plan.bars
    ]
    draft = DraftVisual(**plan.model_dump(exclude={"bars", "text_scale"}), bars=bars)
    return visual_rules(headline, claims)(draft)


def _fact_for(bar: ChartBar, claims: list[SceneClaim]) -> int:
    """The number of the claim from the bar's source that states its value (or the first claim
    from that source, so the rules can say what's wrong)."""
    from_source = [n for n, claim in enumerate(claims, start=1) if claim.source_id == bar.source_id]
    stating = [n for n in from_source if bar.value in numbers(claims[n - 1].text)]
    return (stating or from_source or [len(claims) + 1])[0]


def number_claims(claims: list[SceneClaim]) -> str:
    return "\n".join(f"[F{n}] {claim.text}" for n, claim in enumerate(claims, start=1)) or "(none)"


async def plan_visual(
    scene: VisualInput, models: Models
) -> tuple[SceneVisualPlan, TokenUsage, str]:
    """Plan one scene. Returns the plan, what it cost, and a note when it fell back."""
    allowed = allowed_designs(scene.suggested, scene.claims)
    prompt = PROMPT.render(
        topic_title=scene.topic_title,
        video_title=scene.video_title,
        section=scene.section,
        title=scene.title,
        headline=scene.headline,
        narration=scene.narration,
        designs="\n".join(f"- {CATALOGUE[design]}" for design in allowed),
        facts=number_claims(scene.claims),
        previous=scene.previous,
    )
    try:
        draft, usage = await ask_structured(
            models.structured(NODE, DraftVisual, think=THINK),
            DraftVisual,
            [HumanMessage(prompt)],
            model_name=models.model_name(NODE),
            run_name=run_name(scene.topic_id, scene.video_id, f"{NODE}:{scene.position}"),
            check=visual_rules(scene.headline, scene.claims, allowed),
        )
    except StructuredOutputError as error:
        note = f"Shown as a title card: no valid plan after retries ({error})"
        return SceneVisualPlan(design="title"), error.usage, note
    return to_plan(draft, scene.claims), usage, ""
