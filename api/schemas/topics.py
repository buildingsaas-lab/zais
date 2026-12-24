"""API models for topics and their videos. These are the shapes the web client is generated from."""

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from api.db.models import TopicFormat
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


class VideoSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    episode: int
    title: str
    status: Status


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


class TopicDetail(TopicSummary):
    model_config = ConfigDict(
        from_attributes=True, json_schema_serialization_defaults_required=True
    )

    videos: list[VideoSummary]
    decision: TopicDecision | None
    # The topic's latest analysis job, for the Analyzing screen.
    analysis_job_id: uuid.UUID | None = None
