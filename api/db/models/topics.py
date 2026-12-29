import uuid
from enum import StrEnum
from typing import Any

from sqlalchemy import ForeignKey, Index, String, Text, UniqueConstraint, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from api.db.base import Base, IdMixin, TimestampMixin, enum_type, status_column
from api.status import Status


class SceneVisual(StrEnum):
    """What a scene shows while its narration plays."""

    TITLE_CARD = "title_card"
    CODE = "code"
    DIAGRAM = "diagram"
    CHART = "chart"
    SCREEN = "screen"


class TopicFormat(StrEnum):
    """One long video, a series of them, or (asked for on the New topic form) stand-alone shorts."""

    SINGLE = "single"
    SERIES = "series"
    SHORTS = "shorts"


class VideoFormat(StrEnum):
    """A long video is 16:9 for YouTube; a short is 9:16, at most 60 s, made from a long one or,
    in a shorts-only topic, standing on its own."""

    LONG = "long"
    SHORT = "short"


class Topic(IdMixin, TimestampMixin, Base):
    """The root of the hierarchy. Owns the shared research pack (from M5) and its videos."""

    __tablename__ = "topics"

    title: Mapped[str]
    brief: Mapped[str] = mapped_column(default="", server_default="")
    status: Mapped[Status] = status_column()
    # What the person asked for.
    audience: Mapped[str] = mapped_column(
        String(100), default="Intermediate devs", server_default="Intermediate devs"
    )
    target_minutes: Mapped[int] = mapped_column(default=25, server_default="25")
    # Only stand-alone 9:16 shorts, no long video: the analysis plans shorts, not episodes.
    shorts_only: Mapped[bool] = mapped_column(default=False, server_default=text("false"))
    # What the topic analysis decided (None until it has run): format, and the scored rubric.
    format: Mapped[TopicFormat | None] = mapped_column(enum_type(TopicFormat, "topic_format"))
    decision: Mapped[dict[str, Any] | None]
    # Why the fact check stopped, e.g. "Round 2: 3 of 4 flagged facts now supported".
    fact_check_note: Mapped[str | None]

    videos: Mapped[list["Video"]] = relationship(
        back_populates="topic", cascade="all, delete-orphan", order_by="Video.episode"
    )


class Video(IdMixin, TimestampMixin, Base):
    """One video of a topic: a single video, one episode of a series, a short made from one of
    those (`parent_id`), or a stand-alone short of a shorts-only topic (no parent). A video
    without a parent has an `episode` unique in its topic; a short's is unique under its long
    video."""

    __tablename__ = "videos"
    __table_args__ = (
        Index(
            "uq_videos_episode",
            "topic_id",
            "episode",
            unique=True,
            postgresql_where=text("parent_id IS NULL"),
        ),
        Index(
            "uq_videos_short",
            "parent_id",
            "episode",
            unique=True,
            postgresql_where=text("parent_id IS NOT NULL"),
        ),
    )

    topic_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("topics.id", ondelete="CASCADE"))
    episode: Mapped[int] = mapped_column(default=1, server_default="1")
    title: Mapped[str]
    status: Mapped[Status] = status_column()
    format: Mapped[VideoFormat] = mapped_column(
        enum_type(VideoFormat, "video_format"), default=VideoFormat.LONG, server_default="long"
    )
    # The long video a short was made from.
    parent_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("videos.id", ondelete="CASCADE"))
    # From the episode plan: {"outcomes": [...], "outline": [...]}. None for videos added by hand.
    # A short's also has "short": the moment it was picked for (graph.schemas.ShortPlan).
    plan: Mapped[dict[str, Any] | None]
    # How the narration is spoken: provider, voice, speed, scene gap (api/schemas/voiceover.py).
    # Empty means the defaults.
    voice_settings: Mapped[dict[str, Any]] = mapped_column(default=dict, server_default="{}")
    # How the video renders: quality, frame rate, resolution (api/schemas/render.py).
    # Empty means the defaults.
    render_settings: Mapped[dict[str, Any]] = mapped_column(default=dict, server_default="{}")

    topic: Mapped[Topic] = relationship(back_populates="videos")
    scenes: Mapped[list["Scene"]] = relationship(
        back_populates="video", cascade="all, delete-orphan", order_by="Scene.position"
    )


class Scene(IdMixin, TimestampMixin, Base):
    """One scene of a video's script. Editing its narration makes its clip and render stale."""

    __tablename__ = "scenes"
    __table_args__ = (UniqueConstraint("video_id", "position"),)

    video_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("videos.id", ondelete="CASCADE"))
    position: Mapped[int]
    # The outline heading (from the episode plan) this scene belongs to.
    section: Mapped[str] = mapped_column(default="", server_default="")
    title: Mapped[str] = mapped_column(default="", server_default="")
    narration: Mapped[str] = mapped_column(default="", server_default="")
    # sha256 of the narration; a clip made from a different hash is stale.
    narration_hash: Mapped[str] = mapped_column(String(64), default="", server_default="")
    # The headline shown on screen, at most 6 words.
    on_screen_text: Mapped[str] = mapped_column(default="", server_default="")
    visual: Mapped[SceneVisual] = mapped_column(
        enum_type(SceneVisual, "scene_visual"),
        default=SceneVisual.TITLE_CARD,
        server_default=SceneVisual.TITLE_CARD.value,
    )
    # [{"text", "source_id"}]: the facts the narration states, each backed by a source.
    claims: Mapped[list[dict[str, Any]]] = mapped_column(default=list, server_default="[]")
    # Narration sentences that state a fact no claim covers: flagged for review, never fact.
    flagged_sentences: Mapped[list[str]] = mapped_column(default=list, server_default="{}")
    # The scene's HyperFrames file (render/writer.py); None until it is written.
    visual_html: Mapped[str | None] = mapped_column(Text)
    # What it was written for (api/render.py scene_key): narration, clip and timing. A scene
    # written for another key is stale.
    visual_key: Mapped[str] = mapped_column(String(64), default="", server_default="")
    # Who wrote it, as `provider:model` ("claude-code:claude-opus-5-5"), or "title_card".
    visual_writer: Mapped[str] = mapped_column(String(80), default="", server_default="")
    # The writer's sentence on what the scene shows.
    visual_summary: Mapped[str] = mapped_column(Text, default="", server_default="")
    # The creator's direction for this scene, given to its writer every time.
    visual_note: Mapped[str] = mapped_column(Text, default="", server_default="")
    status: Mapped[Status] = status_column()

    video: Mapped[Video] = relationship(back_populates="scenes")
