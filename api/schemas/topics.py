"""API models for topics and their videos. These are the shapes the web client is generated from."""

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from api.status import Status


class TopicCreate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    title: str = Field(min_length=1, max_length=200)
    brief: str = Field(default="", max_length=4000)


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
    videos: list[VideoSummary]
