import uuid
from datetime import datetime
from enum import StrEnum
from typing import Any

from sqlalchemy import ForeignKey, Numeric, String
from sqlalchemy.orm import Mapped, MappedColumn, mapped_column

from api.db.base import Base, IdMixin, TimestampMixin, enum_type, status_column
from api.status import Status


class JobKind(StrEnum):
    ANALYZE_TOPIC = "analyze_topic"
    WRITE_SCRIPT = "write_script"
    VOICEOVER = "voiceover"
    WRITE_SCENES = "write_scenes"
    RENDER = "render"


class StopReason(StrEnum):
    """Why a job stopped running. A job paused at `over_budget` can be resumed."""

    DONE = "done"
    CANCELLED = "cancelled"
    OVER_BUDGET = "over_budget"
    REVIEW = "review"  # paused for the user to review its work (e.g. a script)
    ERROR = "error"


def money_column() -> MappedColumn[float]:
    # Dollars to 4 decimal places, read back as float: precise enough for tracking spend.
    return mapped_column(Numeric(10, 4, asdecimal=False), default=0, server_default="0")


class Job(IdMixin, TimestampMixin, Base):
    """Long work done by a worker. The job id is also the LangGraph thread_id.

    Status: `not_started` while queued, `running`, `needs_you` when paused (over budget, or
    waiting for a review),
    then `done` or `failed`; `stop_reason` records why it stopped.
    """

    __tablename__ = "jobs"

    kind: Mapped[JobKind] = mapped_column(enum_type(JobKind, "job_kind"))
    topic_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("topics.id", ondelete="CASCADE"), index=True
    )
    video_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("videos.id", ondelete="CASCADE"), index=True
    )
    status: Mapped[Status] = status_column()
    params: Mapped[dict[str, Any]] = mapped_column(default=dict, server_default="{}")

    progress: Mapped[float] = mapped_column(default=0, server_default="0")
    # The last step the job finished; a resumed job carries on after it.
    step: Mapped[str | None] = mapped_column(String(64))
    cancel_requested: Mapped[bool] = mapped_column(default=False, server_default="false")

    budget_usd: Mapped[float] = money_column()
    cost_usd: Mapped[float] = money_column()
    input_tokens: Mapped[int] = mapped_column(default=0, server_default="0")
    output_tokens: Mapped[int] = mapped_column(default=0, server_default="0")

    stop_reason: Mapped[StopReason | None] = mapped_column(enum_type(StopReason, "stop_reason"))
    error: Mapped[str | None]
    started_at: Mapped[datetime | None]
    finished_at: Mapped[datetime | None]
