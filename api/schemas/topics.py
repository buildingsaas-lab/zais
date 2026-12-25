"""API models for topics and their videos. These are the shapes the web client is generated from."""

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from api.db.models import TopicFormat, VideoFormat
from api.schemas.research import ResearchSummary
from api.status import Status
from graph.schemas import TopicDecision


class TopicCreate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    title: str = Field(min_length=1, max_length=200)
    brief: str = Field(default="", max_length=4000)
    audience: str = Field(default="Intermediate devs", min_length=1, max_length=100)
    target_minutes: int = Field(default=25, ge=5, le=120, description="Target length of one video")
    # Spend limit for the analysis job; the API's JOB_BUDGET_USD when left out.
    budget_usd: float | None = Field(default=None, gt=0, le=100)


class VideoPlan(BaseModel):
    """What the episode plan says a video covers."""

    outcomes: list[str]
    outline: list[str]


class VideoSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    # A long video's episode in its topic; a short's number under its long video.
    episode: int
    title: str
    status: Status
    format: VideoFormat = VideoFormat.LONG
    # From the topic's episode plan; None for a video added by hand.
    plan: VideoPlan | None
    # Where its script is: not started, being written, waiting for review, approved.
    script_status: Status = Status.NOT_STARTED
    # Where its voiceover is: not started, being made, a clip to redo or check, done.
    voice_status: Status = Status.NOT_STARTED
    render_status: Status = Status.NOT_STARTED
    # A long video's shorts (9:16), in order.
    shorts: list["VideoSummary"] = Field(default_factory=list)


class TopicSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    title: str
    brief: str
    status: Status
    audience: str
    target_minutes: int
    # Set by the topic analysis; None until it has run.
    format: TopicFormat | None
    created_at: datetime
    updated_at: datetime
    # How many long videos the topic has (the episode plan adds them); shorts aren't counted.
    video_count: int = 0


class TopicDetail(TopicSummary):
    model_config = ConfigDict(
        from_attributes=True, json_schema_serialization_defaults_required=True
    )

    videos: list[VideoSummary]
    decision: TopicDecision | None
    research: ResearchSummary = ResearchSummary(facts=0, sources=0, flagged=0)
    # Why the fact check stopped; None until the research has run.
    fact_check_note: str | None
    # The topic's latest analysis job, for the Analyzing screen.
    analysis_job_id: uuid.UUID | None = None
