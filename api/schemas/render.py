"""API models for the Render tab: each scene as its writer wrote it, the render settings, the
latest render and its critic log."""

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from api.db.models import RenderBackend
from api.schemas.jobs import JobSummary
from api.schemas.logos import LogoBox, LogoOut, ShownLogo
from api.status import Status
from graph.schemas import SceneVisual
from render.logo import LogoSize
from voice.timestamps import WordTiming


class RenderSettings(BaseModel):
    """How a video renders. Saved on the video; an empty dict means these defaults."""

    model_config = ConfigDict(extra="ignore")

    backend: RenderBackend = RenderBackend.HYPERFRAMES
    quality: Literal["draft", "standard", "high"] = "standard"
    fps: Literal[30, 60] = 30
    resolution: Literal["1080p", "4k"] = "1080p"
    # The logo top right: the default logo, the brand's mark, none, or an uploaded logo's id.
    logo: Literal["default", "mark", "none"] | uuid.UUID = "default"
    logo_size: LogoSize = "medium"


# missing: never written; stale: written for a narration or clip that has since changed.
VisualState = Literal["missing", "stale", "ready"]


class RenderScene(BaseModel):
    scene_id: uuid.UUID
    position: int
    section: str
    title: str
    headline: str
    narration: str
    suggested: SceneVisual  # the visual the script writer asked for
    visual_state: VisualState
    # Who wrote it (`claude-code:claude-opus-5-5`, `anthropic:...`, or `title_card` when no
    # writer could), what it shows in a sentence, and the creator's direction for it.
    writer: str
    summary: str
    note: str
    stills: list[str]  # links to a few frames of the scene as written
    can_write: bool  # its voiceover clip is ready, so it can be written
    # The scene's place in the video, once every clip is ready (seconds): when its picture
    # starts, when its voice starts (scene 1 has a lead-in), and how long the picture lasts.
    start: float | None
    voice_start: float | None
    duration: float | None
    words: list[WordTiming]


class CriticEntry(BaseModel):
    status: Status
    title: str
    detail: str = ""


class RenderOut(BaseModel):
    id: uuid.UUID
    status: Status
    attempt: int
    max_attempts: int
    video_url: str | None
    critic_log: list[CriticEntry]
    stop_reason: str | None
    created_at: datetime
    # False once a scene, a clip or a setting changed since this render.
    current: bool


class RenderView(BaseModel):
    video_id: uuid.UUID
    status: Status
    script_approved: bool
    scene_job: JobSummary | None
    render_job: JobSummary | None
    settings: RenderSettings
    logo: ShownLogo  # what `settings.logo` comes to
    logo_box: LogoBox  # where it goes, at `settings.logo_size`
    logos: list[LogoOut]  # every uploaded logo, to pick from
    scenes: list[RenderScene]
    render: RenderOut | None
    to_write: int  # scenes that can be written and are missing or stale
    # The scene writers in the order they are tried, as `provider:model`.
    writers: list[str]
    # The most writing `to_write` scenes may cost through the API, if Claude Code can't.
    write_budget_usd: float
    can_render: bool
    # Why the video can't render yet, in words for the page.
    blockers: list[str]


class RewriteScene(BaseModel):
    """Write one scene again, changing it as the note says. The note stays with the scene and is
    given to its writer every time; an empty note clears it."""

    note: str = Field(default="", max_length=1000)
