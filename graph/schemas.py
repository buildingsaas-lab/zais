"""Typed data the graph's nodes take and return. Every LLM answer is validated against one of these.

Changing a model here changes what the LLM is asked for: ask first (see CLAUDE.md).
"""

import re
from typing import Literal

from pydantic import BaseModel, Field, field_validator, model_validator

from graph.script_text import drop_repeats

# ── Inputs ───────────────────────────────────────────────────────────────────


class TopicInput(BaseModel):
    """What the person asked for, as the graph sees it."""

    topic_id: str
    title: str
    brief: str = ""
    audience: str
    target_minutes: int = Field(ge=5, le=120, description="Target length of one video")


# ── Topic analysis ───────────────────────────────────────────────────────────


class Breadth(BaseModel):
    label: Literal["Narrow", "Medium", "Wide"]
    score: float = Field(ge=0, le=1, description="0 = one narrow idea, 1 = a whole field")
    reason: str = Field(max_length=300)


class TopicAssessment(BaseModel):
    """The LLM's read of a topic. The single-or-series call is made from it in code (rubric.py)."""

    breadth: Breadth
    prerequisites: list[str] = Field(
        max_length=10, description="Concepts a viewer must already know, short names"
    )
    estimated_minutes: int = Field(
        ge=2, le=300, description="Minutes of video needed to teach the topic well"
    )
    outcomes: list[str] = Field(
        min_length=1, max_length=8, description="Distinct things a viewer can do afterwards"
    )
    summary: str = Field(max_length=400, description="One sentence: what the topic covers")


class DecisionSignal(BaseModel):
    """One rubric criterion: what it measured, and its 0-1 score."""

    name: str
    value: str
    score: float = Field(ge=0, le=1)


class TopicDecision(BaseModel):
    format: Literal["single", "series"]
    videos: int = Field(ge=1, le=6)
    reason: str
    total_score: float = Field(ge=0, le=1)
    signals: list[DecisionSignal]


# ── Spend ────────────────────────────────────────────────────────────────────


class TokenUsage(BaseModel):
    """Tokens one node used, by model; the worker prices it against the job's budget."""

    model: str
    input_tokens: int = 0
    output_tokens: int = 0


# ── Research ─────────────────────────────────────────────────────────────────

SourceKind = Literal["web", "docs", "github", "paper"]


class ResearchQuestion(BaseModel):
    """One question for one research worker; each kind of worker reads a different place."""

    kind: SourceKind
    question: str = Field(max_length=200, description="What this worker should find out")
    search_query: str = Field(max_length=120, description="Short search engine query")


class ResearchPlan(BaseModel):
    questions: list[ResearchQuestion] = Field(
        min_length=1, max_length=4, description="At most one question per kind"
    )


class ExtractedFact(BaseModel):
    claim: str = Field(max_length=300, description="One checkable statement, in plain words")
    source: int = Field(ge=0, description="The [S#] number it comes from; 0 if none")


class ExtractedFacts(BaseModel):
    """What the LLM pulled out of one worker's sources."""

    facts: list[ExtractedFact] = Field(max_length=8)


class ResearchFact(BaseModel):
    """A fact in the research pack. `source_id` is a `sources` row; None means unsourced."""

    kind: SourceKind
    question: str
    claim: str
    source_id: str | None


# ── Fact check ───────────────────────────────────────────────────────────────

Verdict = Literal["supported", "disputed", "unsourced"]


class ClaimVerdict(BaseModel):
    fact: int = Field(ge=1, description="The [F#] number of the fact")
    verdict: Verdict
    reason: str = Field(max_length=300)


class ClaimVerdicts(BaseModel):
    """The LLM's verdicts on one batch of facts."""

    verdicts: list[ClaimVerdict]


class FactCheck(BaseModel):
    """The verdict on one fact, in the same order as the facts. `source_id` is the source it was
    checked against, which round 2 may have replaced."""

    verdict: Verdict
    reason: str
    source_id: str | None
    round: int = Field(ge=1, le=2)


# ── Episode plan ─────────────────────────────────────────────────────────────


class PlannedVideo(BaseModel):
    title: str = Field(max_length=90)
    outcomes: list[str] = Field(
        min_length=1, max_length=5, description="What a viewer can do after this video"
    )
    outline: list[str] = Field(
        min_length=3, max_length=10, description="Section headings, in order"
    )


class EpisodePlan(BaseModel):
    videos: list[PlannedVideo] = Field(min_length=1, max_length=6)


# ── Script ───────────────────────────────────────────────────────────────────
# Written one outline section at a time. Limits are checked in code and stated in the prompt:
# a limit that lives only in a Field description is ignored by the model (media spike).

SceneVisual = Literal["title_card", "code", "diagram", "chart", "screen"]


class VideoInput(BaseModel):
    """What the script graph is given about the video to write."""

    topic_id: str
    video_id: str
    topic_title: str
    title: str
    audience: str
    target_minutes: int
    outcomes: list[str]
    outline: list[str]


class ScriptFact(BaseModel):
    """A fact the fact check supported, the only kind a script may state."""

    claim: str
    source_id: str


class DraftClaim(BaseModel):
    """A fact a scene states, as the LLM gives it: `fact` is the [F#] label."""

    text: str = Field(max_length=300)
    fact: int = Field(ge=1)


EMPTY_CALL = re.compile(r"\b(\w+)\(\)")


class DraftScene(BaseModel):
    title: str = Field(max_length=60)
    narration: str
    on_screen_text: str = Field(max_length=60, description="A headline of at most 6 words")
    visual: SceneVisual
    claims: list[DraftClaim] = Field(max_length=6)

    @field_validator("narration")
    @classmethod
    def drop_empty_calls(cls, narration: str) -> str:
        """`interrupt()` is read aloud as "interrupt": drop the brackets a voice can't say.
        Other symbols go back to the writer (see write_script's checks)."""
        return EMPTY_CALL.sub(r"\1", narration).strip()


class ScriptSection(BaseModel):
    """The LLM's scenes for one outline section."""

    scenes: list[DraftScene] = Field(min_length=1, max_length=4)

    @model_validator(mode="after")
    def drop_repeated_sentences(self) -> "ScriptSection":
        """A sentence said twice is said once (the length checks then see what's left)."""
        narrations = drop_repeats([scene.narration for scene in self.scenes])
        for scene, narration in zip(self.scenes, narrations, strict=True):
            scene.narration = narration
        return self


class SceneClaim(BaseModel):
    text: str
    source_id: str


class ScriptScene(BaseModel):
    """One scene of the script, as saved and reviewed."""

    section: str
    title: str
    narration: str
    on_screen_text: str
    visual: SceneVisual
    claims: list[SceneClaim]
    # Sentences that state a fact no claim covers: shown in review, never passed as fact.
    flagged_sentences: list[str] = Field(default_factory=list)


class SentenceCheck(BaseModel):
    """The LLM's reading of one narration sentence: `sentence` is the [N#] label, `claim` the
    [F#] fact that backs it (0 if none)."""

    sentence: int = Field(ge=1)
    factual: bool
    claim: int = Field(ge=0)


class SentenceChecks(BaseModel):
    sentences: list[SentenceCheck]


class ReviewDecision(BaseModel):
    """The reviewer's answer when the script pauses: approve it, or ask for changes."""

    action: Literal["approve", "revise"]
    note: str = Field(default="", max_length=2000)
    # The script as the reviewer left it, edits included.
    scenes: list[ScriptScene]


# ── Visual plan ──────────────────────────────────────────────────────────────
# One design per scene, built on HyperFrames registry blocks (render/templates). The LLM only
# picks the design and fills its content; layout and motion live in the templates.

SceneDesign = Literal["title", "points", "code", "code_focus", "diff", "flow", "chart"]
CodeLanguage = Literal["python", "typescript", "bash", "text"]

# What fits on a 1920×1080 frame above the captions; the templates are sized for these.
CODE_LINES = 14
CODE_LINE_CHARS = 72  # what the code editor fits at its 28 px type, with room to spare
POINT_CHARS = 60
NODE_CHARS = 28  # three lines in the narrowest node (4 in a row)


class FlowEdge(BaseModel):
    """An arrow between two flowchart nodes, by their number (1 for the first node)."""

    source: int = Field(ge=1)
    target: int = Field(ge=1)
    label: str = Field(default="", max_length=20)


class DraftBar(BaseModel):
    """A chart bar as the LLM gives it: `fact` is the [F#] label of the fact with its number."""

    label: str = Field(max_length=18)
    value: float
    fact: int = Field(ge=1)


class ChartBar(BaseModel):
    label: str = Field(max_length=18)
    value: float
    source_id: str


class VisualContent(BaseModel):
    """A scene's design and what it shows. Fields its design doesn't use stay empty."""

    design: SceneDesign
    # title: the headline word drawn in the accent colour.
    emphasis: str = Field(default="", max_length=30)
    # points: 2 to 4 short lines, in the order the narration says them.
    points: list[str] = Field(default_factory=list, max_length=4)
    # code, code_focus, diff: the code shown (for diff, the code after the change).
    language: CodeLanguage = "python"
    code: list[str] = Field(default_factory=list, max_length=CODE_LINES)
    code_before: list[str] = Field(default_factory=list, max_length=CODE_LINES)
    # code_focus: the line numbers (1 for the first) to spotlight, in narration order.
    focus: list[int] = Field(default_factory=list, max_length=3)
    # flow: 2 to 6 node labels and the arrows between them.
    nodes: list[str] = Field(default_factory=list, max_length=6)
    edges: list[FlowEdge] = Field(default_factory=list, max_length=8)
    # chart: what the values count, e.g. "ms" or "stars".
    unit: str = Field(default="", max_length=12)


class DraftVisual(VisualContent):
    """The LLM's plan for one scene."""

    bars: list[DraftBar] = Field(default_factory=list, max_length=6)


class SceneVisualPlan(VisualContent):
    """A scene's plan as saved and reviewed: chart values carry the source they came from."""

    bars: list[ChartBar] = Field(default_factory=list, max_length=6)
    # Set by the render critic when the scene's text doesn't fit; 1 is the design's own size.
    text_scale: float = Field(default=1.0, ge=0.5, le=1.0)
