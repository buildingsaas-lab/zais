import uuid

from sqlalchemy import ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column

from api.db.base import Base, IdMixin, TimestampMixin, status_column
from api.status import Status


class Job(IdMixin, TimestampMixin, Base):
    """Long work done by a worker. The job id is also the LangGraph thread_id."""

    __tablename__ = "jobs"

    kind: Mapped[str] = mapped_column(String(64))  # e.g. "analyze_topic", "render"
    topic_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("topics.id", ondelete="CASCADE"), index=True
    )
    video_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("videos.id", ondelete="CASCADE"), index=True
    )
    status: Mapped[Status] = status_column()
    error: Mapped[str | None]
