"""API models for a video's pages: its stages, and its script under review."""

import uuid
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from api.db.models import SceneVisual, TopicFormat, VideoFormat
from api.schemas.jobs import JobSummary
from api.schemas.topics import VideoPlan
from api.status import Status


class VideoStages(BaseModel):
    """Where each stage of the video is. The script, voiceover and render run for real (M8)."""

    script: Status
    voice: Status = Status.NOT_STARTED
    render: Status = Status.NOT_STARTED
    repurpose: Status = Status.NOT_STARTED


class VideoRef(BaseModel):
    """Another video, named: a short's long video, or one of a long video's shorts."""

    id: uuid.UUID
    episode: int
    title: str


class ShortMoment(BaseModel):
    """What a short was planned as: the moment of its long video's script it was picked for
    (`scenes`), or, for a stand-alone short of a shorts-only topic, its idea alone (no scenes)."""

    hook: str
    idea: str
    why: str
    scenes: list[int] = Field(default_factory=list)


class VideoDetail(BaseModel):
    id: uuid.UUID
    topic_id: uuid.UUID
    topic_title: str
    topic_format: TopicFormat | None
    episode: int
    title: str
    plan: VideoPlan | None
    stages: VideoStages
    format: VideoFormat = VideoFormat.LONG
    # A short: the long video it comes from (none for a stand-alone short), and what it was
    # planned as.
    parent: VideoRef | None = None
    short: ShortMoment | None = None
    # A long video: its shorts, in order.
    shorts: list[VideoRef] = Field(default_factory=list)


class WriteScript(BaseModel):
    """How to write a video's script. `shorts`: also pick up to 3 moments for 9:16 shorts."""

    shorts: bool = False


class ClaimOut(BaseModel):
    text: str
    source_id: uuid.UUID
    source_title: str
    source_url: str


class SceneOut(BaseModel):
    id: uuid.UUID
    position: int
    section: str
    title: str
    narration: str
    on_screen_text: str
    visual: SceneVisual
    claims: list[ClaimOut]
    # Sentences stating a fact no claim covers: flagged for review, never passed as fact.
    flagged_sentences: list[str]


class ScriptView(BaseModel):
    video_id: uuid.UUID
    status: Status
    # The latest write_script job; None before the first script is written.
    job: JobSummary | None
    scenes: list[SceneOut]
    # Edits save while the script waits for review and after it's approved.
    can_edit: bool
    # Waiting for review: Approve resumes the graph, or ask for changes.
    in_review: bool
    revisions_left: int
    # For the reviewer: a section a revision couldn't rewrite, or the revision limit.
    review_note: str | None


class SceneEdit(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    narration: str | None = Field(default=None, min_length=1, max_length=4000)
    on_screen_text: str | None = Field(default=None, max_length=60)
    visual: SceneVisual | None = None


class ReviewAnswer(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    action: Literal["approve", "revise"]
    # What to change; needed to request changes.
    note: str = Field(default="", max_length=2000)
