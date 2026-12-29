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
    # Only stand-alone 9:16 shorts, no long video: the analysis plans shorts, not episodes.
    shorts_only: bool = False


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
    """Single video or series, by the rubric; or shorts, when the person asked for shorts only
    (then `videos` is the most shorts the plan may have, and there is no rubric)."""

    format: Literal["single", "series", "shorts"]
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
# A long video is 16:9 for YouTube; a short is 9:16 and at most 60 seconds, made from a long one.
VideoFormat = Literal["long", "short"]
MAX_SHORTS = 3


class ShortIdea(BaseModel):
    """What a vertical short is: its one idea and the hook it opens on. A stand-alone short (a
    shorts-only topic) is planned as this, from the topic's checked facts."""

    title: str = Field(max_length=60)
    hook: str = Field(max_length=200, description="The first line spoken, one sentence")
    idea: str = Field(max_length=300, description="The one idea the short gets across")
    why: str = Field(max_length=300, description="Why it works on its own")


class ShortPlan(ShortIdea):
    """A moment of a long video's script that works on its own as a vertical short."""

    scenes: list[int] = Field(
        min_length=1, max_length=4, description="The numbers of the script's scenes it comes from"
    )


class ShortPlans(BaseModel):
    """The moments picked for shorts, the strongest first."""

    shorts: list[ShortPlan] = Field(min_length=1, max_length=MAX_SHORTS)


class ShortIdeas(BaseModel):
    """A shorts-only topic's plan: the ideas for its shorts, the strongest first."""

    shorts: list[ShortIdea] = Field(min_length=1, max_length=MAX_SHORTS)


class VideoInput(BaseModel):
    """What the script graph is given about the video to write. A long video with `shorts` also
    gets its shorts picked. A short has its `short` plan; one made from a long video also has the
    long script's `excerpt` (the narration of the scenes it comes from), and `title` is the long
    video's. A `stand_alone` short (a shorts-only topic) has no long video: `title` is its own."""

    topic_id: str
    video_id: str
    topic_title: str
    title: str
    audience: str
    target_minutes: int
    outcomes: list[str]
    outline: list[str]
    format: VideoFormat = "long"
    shorts: bool = False
    short: ShortIdea | None = None
    stand_alone: bool = False
    excerpt: list[str] = Field(default_factory=list)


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
