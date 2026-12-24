"""API models for topics and their videos. These are the shapes the web client is generated from."""

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from api.status import Status


class TopicCreate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    title: str = Field(min_length=1, max_length=200)
    brief: str = Field(default="", max_length=4000)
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
    created_at: datetime
    updated_at: datetime


class TopicDetail(TopicSummary):
    model_config = ConfigDict(
        from_attributes=True, json_schema_serialization_defaults_required=True
    )

    videos: list[VideoSummary]
    # The topic's latest analysis job, for the Analyzing screen.
    analysis_job_id: uuid.UUID | None = None
