"""The media library: my own SFX, memes and video clips (see docs/pipeline.md, Media Library)."""

import uuid
from datetime import datetime
from enum import StrEnum

from sqlalchemy import ForeignKey, String, func, text
from sqlalchemy.orm import Mapped, mapped_column

from api.db.base import Base, IdMixin, TimestampMixin, enum_type, status_column, utc_now
from api.status import Status


class LibraryKind(StrEnum):
    SFX = "sfx"
    MEME = "meme"
    VIDEO = "video"


class CueRole(StrEnum):
    """How a library asset is used in a scene (a `MediaCue`'s role)."""

    SFX = "sfx"
    OVERLAY = "overlay"
    CUTAWAY = "cutaway"


class LibraryAsset(IdMixin, TimestampMixin, Base):
    """One uploaded file. `embedding` and `search_tsv` come in M7.5 with the embed model."""

    __tablename__ = "library_assets"

    kind: Mapped[LibraryKind] = mapped_column(enum_type(LibraryKind, "kind"))
    title: Mapped[str]
    description: Mapped[str] = mapped_column(default="", server_default="")  # what it is
    use_when: Mapped[str] = mapped_column(default="", server_default="")  # when to use it
    tags: Mapped[list[str]] = mapped_column(default=list, server_default=text("'{}'"))
    auto_description: Mapped[str | None]
    auto_tags: Mapped[list[str]] = mapped_column(default=list, server_default=text("'{}'"))
    transcript: Mapped[str | None]
    duration: Mapped[float | None]  # seconds
    width: Mapped[int | None]
    height: Mapped[int | None]
    has_audio: Mapped[bool | None]
    loop: Mapped[bool] = mapped_column(default=False, server_default=text("false"))
    trim_in: Mapped[float | None]  # seconds
    trim_out: Mapped[float | None]  # seconds
    license_note: Mapped[str | None]
    # sha256 of the file, known after probing; used to dedupe and cache descriptions.
    file_hash: Mapped[str | None] = mapped_column(String(64), unique=True)
    object_key: Mapped[str]
    preview_key: Mapped[str | None]
    status: Mapped[Status] = status_column()
    error: Mapped[str | None]


class AssetUsage(IdMixin, Base):
    """A library asset used in a video. Feeds "used in" and repeat-avoidance in the planner."""

    __tablename__ = "asset_usages"

    asset_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("library_assets.id", ondelete="CASCADE"), index=True
    )
    video_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("videos.id", ondelete="CASCADE"), index=True
    )
    scene_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("scenes.id", ondelete="SET NULL"))
    role: Mapped[CueRole] = mapped_column(enum_type(CueRole, "role"))
    created_at: Mapped[datetime] = mapped_column(
        default=utc_now, server_default=func.now(), sort_order=1
    )
