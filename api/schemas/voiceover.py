"""API models for a video's voiceover: its voice settings and a clip per scene."""

import uuid
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from api.db.models import VoiceProvider
from api.schemas.jobs import JobSummary
from api.status import Status
from voice.timestamps import WordTiming
from voice.tts import DEFAULT_VOICE


class VoiceSettings(BaseModel):
    """How a video's narration is spoken. Saved on the video; each clip records what it used."""

    model_config = ConfigDict(extra="ignore")

    provider: VoiceProvider = VoiceProvider.KOKORO
    voice: str = Field(default=DEFAULT_VOICE, pattern=r"^[a-z]{2}_[a-z]+$")  # e.g. af_heart
    speed: float = Field(default=1.0, ge=0.8, le=1.2)
    # Silence between scenes in the render (M8); clips don't change with it.
    scene_gap_ms: int = Field(default=400, ge=0, le=2000)


# Why a clip no longer matches its scene: the narration was edited, or the voice or speed changed.
Stale = Literal["script_changed", "voice_changed"]


class ClipOut(BaseModel):
    id: uuid.UUID
    status: Status  # needs_you: Whisper heard too little of the script, so listen to it
    provider: VoiceProvider
    voice: str
    speed: float
    duration: float | None  # seconds
    audio_url: str | None  # a playback link that works for an hour
    words: list[WordTiming]
    problem: str | None  # why it failed, or what to listen for
    stale: Stale | None


class VoiceScene(BaseModel):
    scene_id: uuid.UUID
    position: int
    title: str
    word_count: int
    clip: ClipOut | None  # the scene's latest clip


class VoiceoverView(BaseModel):
    video_id: uuid.UUID
    status: Status
    # The latest voiceover job; None before the first voiceover.
    job: JobSummary | None
    settings: VoiceSettings
    scenes: list[VoiceScene]
    script_approved: bool
    # Scenes with no clip, a stale clip or a failed one: what "Regenerate changed" makes.
    to_make: int
