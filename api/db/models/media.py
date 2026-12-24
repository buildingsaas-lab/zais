"""What a video produces: voiceover clips, renders and repurposed assets."""

import uuid
from enum import StrEnum
from typing import Any

from sqlalchemy import ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column

from api.db.base import Base, IdMixin, TimestampMixin, enum_type, status_column
from api.status import Status


class VoiceProvider(StrEnum):
    KOKORO = "kokoro"
    QWEN_CLONE = "qwen_clone"


class RenderBackend(StrEnum):
    HYPERFRAMES = "hyperframes"
    REMOTION = "remotion"


class Platform(StrEnum):
    SHORT = "short"
    X_THREAD = "x_thread"
    LINKEDIN = "linkedin"
    NEWSLETTER = "newsletter"
    BLOG = "blog"
    YOUTUBE_METADATA = "youtube_metadata"


class Clip(IdMixin, TimestampMixin, Base):
    """The voiceover for one scene, with its word timings."""

    __tablename__ = "clips"

    scene_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("scenes.id", ondelete="CASCADE"), index=True
    )
    provider: Mapped[VoiceProvider] = mapped_column(enum_type(VoiceProvider, "provider"))
    voice: Mapped[str]
    speed: Mapped[float] = mapped_column(default=1.0, server_default="1.0")
    # The scene narration this clip was made from; differs from the scene's hash when stale.
    narration_hash: Mapped[str] = mapped_column(String(64))
    # hash(narration + voice + speed): the WAV cache key.
    cache_key: Mapped[str] = mapped_column(String(64), index=True)
    object_key: Mapped[str | None]
    duration: Mapped[float | None]  # seconds
    # [{"index", "word", "start", "end"}], seconds from the clip start.
    word_timings: Mapped[list[dict[str, Any]] | None]
    status: Mapped[Status] = status_column()
    error: Mapped[str | None]


class Render(IdMixin, TimestampMixin, Base):
    """One render attempt of a video, with the critic's notes."""

    __tablename__ = "renders"

    video_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("videos.id", ondelete="CASCADE"), index=True
    )
    backend: Mapped[RenderBackend] = mapped_column(
        enum_type(RenderBackend, "backend"),
        default=RenderBackend.HYPERFRAMES,
        server_default=RenderBackend.HYPERFRAMES.value,
    )
    # hash(composition): the render cache key.
    composition_hash: Mapped[str | None] = mapped_column(String(64), index=True)
    attempt: Mapped[int] = mapped_column(default=1, server_default="1")
    object_key: Mapped[str | None]
    critic_log: Mapped[list[dict[str, Any]]] = mapped_column(default=list, server_default="[]")
    stop_reason: Mapped[str | None]
    status: Mapped[Status] = status_column()
    error: Mapped[str | None]


class Asset(IdMixin, TimestampMixin, Base):
    """A repurposed output of a video: a 9:16 short, a post, or YouTube metadata."""

    __tablename__ = "assets"

    video_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("videos.id", ondelete="CASCADE"), index=True
    )
    platform: Mapped[Platform] = mapped_column(enum_type(Platform, "platform"))
    content: Mapped[str | None]  # text posts
    object_key: Mapped[str | None]  # media files (shorts)
    status: Mapped[Status] = status_column()
    error: Mapped[str | None]
