"""API models for jobs and the events a job sends while it runs.

Events go to Redis as they happen, out over SSE (`GET /jobs/{id}/events`), and back in full
with `GET /jobs/{id}`. The web client gets them as generated types and folds them into state.
"""

import uuid
from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter

from api.db.base import utc_now
from api.db.models.jobs import JobKind, StopReason
from api.status import Status
from graph.schemas import DecisionSignal


class EventBase(BaseModel):
    # Fields with defaults are still always sent, so the web types mark them required.
    model_config = ConfigDict(json_schema_serialization_defaults_required=True)

    at: datetime = Field(default_factory=utc_now)


# ── Any job ──────────────────────────────────────────────────────────────────


class JobStateEvent(EventBase):
    """The job's own status changed. `done` and `failed` are the last event a job sends."""

    type: Literal["job"] = "job"
    status: Status
    stop_reason: StopReason | None = None
    message: str | None = None


class ProgressEvent(EventBase):
    type: Literal["progress"] = "progress"
    value: float = Field(ge=0, le=1)


class UsageEvent(EventBase):
    """Spend so far against the job's budget."""

    type: Literal["usage"] = "usage"
    input_tokens: int
    output_tokens: int
    cost_usd: float
    budget_usd: float


class LogEvent(EventBase):
    """One line for the activity log (Analyzing) or the critic log (Render)."""

    type: Literal["log"] = "log"
    title: str
    detail: str | None = None
    status: Status | None = None


# ── Topic analysis ───────────────────────────────────────────────────────────

AnalysisStep = Literal["analyze", "research", "fact_check", "plan"]


class StepEvent(EventBase):
    type: Literal["step"] = "step"
    step: AnalysisStep
    status: Status


class DecisionEvent(EventBase):
    """Single video or series, and why."""

    type: Literal["decision"] = "decision"
    format: Literal["single", "series"]
    videos: int
    reason: str
    signals: list[DecisionSignal] = Field(default_factory=list)


class ResearchWorkerEvent(EventBase):
    """One parallel research worker's progress; a later event for the same name replaces it."""

    type: Literal["worker"] = "worker"
    name: str
    status: Status
    progress: float = Field(ge=0, le=1)
    note: str


class ResearchTotalsEvent(EventBase):
    type: Literal["research_totals"] = "research_totals"
    sources: int
    facts: int


# ── Render ───────────────────────────────────────────────────────────────────


class RenderAttemptEvent(EventBase):
    """The render critic started another try; the loop stops at `max_attempts`."""

    type: Literal["render_attempt"] = "render_attempt"
    scene_position: int | None
    attempt: int
    max_attempts: int


JobEvent = Annotated[
    JobStateEvent
    | ProgressEvent
    | UsageEvent
    | LogEvent
    | StepEvent
    | DecisionEvent
    | ResearchWorkerEvent
    | ResearchTotalsEvent
    | RenderAttemptEvent,
    Field(discriminator="type"),
]

job_event_adapter: TypeAdapter[JobEvent] = TypeAdapter(JobEvent)


class JobEventRecord(BaseModel):
    """An event as stored: `id` is its place in the job's event stream (also the SSE id)."""

    id: str
    event: JobEvent


# ── Jobs ─────────────────────────────────────────────────────────────────────


class JobSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    kind: JobKind
    topic_id: uuid.UUID | None
    video_id: uuid.UUID | None
    status: Status
    stop_reason: StopReason | None
    error: str | None
    progress: float
    budget_usd: float
    cost_usd: float
    input_tokens: int
    output_tokens: int
    created_at: datetime
    started_at: datetime | None
    finished_at: datetime | None


class JobDetail(JobSummary):
    """The job plus every event it has sent so far, oldest first."""

    events: list[JobEventRecord]


class JobResume(BaseModel):
    """Continue a job that paused over budget, with a higher budget."""

    budget_usd: float = Field(gt=0, le=100)


class RenderDemoCreate(BaseModel):
    """Start a dummy render job (until real renders land in M8)."""

    scene_position: int = Field(default=2, ge=1)
