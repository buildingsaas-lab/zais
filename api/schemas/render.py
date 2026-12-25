"""API models for the Render tab: each scene's visual plan, the render settings, the latest render
and its critic log."""

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict

from api.db.models import RenderBackend
from api.schemas.jobs import JobSummary
from api.status import Status
from graph.schemas import SceneVisual, SceneVisualPlan
from voice.timestamps import WordTiming


class RenderSettings(BaseModel):
    """How a video renders. Saved on the video; an empty dict means these defaults."""

    model_config = ConfigDict(extra="ignore")

    backend: RenderBackend = RenderBackend.HYPERFRAMES
    quality: Literal["draft", "standard", "high"] = "standard"
    fps: Literal[30, 60] = 30
    resolution: Literal["1080p", "4k"] = "1080p"


# missing: never planned; stale: planned from narration that has since changed.
PlanState = Literal["missing", "stale", "ready"]


class RenderScene(BaseModel):
    scene_id: uuid.UUID
    position: int
    section: str
    title: str
    headline: str
    narration: str
    suggested: SceneVisual  # the visual the script writer asked for
    plan: SceneVisualPlan | None
    plan_state: PlanState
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
    plan_job: JobSummary | None
    render_job: JobSummary | None
    settings: RenderSettings
    scenes: list[RenderScene]
    render: RenderOut | None
    to_plan: int  # scenes whose plan is missing or stale
    can_render: bool
    # Why the video can't render yet, in words for the page.
    blockers: list[str]
