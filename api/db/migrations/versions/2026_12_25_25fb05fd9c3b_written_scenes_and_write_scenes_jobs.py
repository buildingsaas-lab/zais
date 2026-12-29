"""written scenes and write_scenes jobs

Scenes trade their visual plan for the HyperFrames file a writer wrote (render/writer.py): its
HTML, the key it was written for, who wrote it, its summary and the creator's note. Plans are
dropped: no template reads them any more. Jobs swap the plan_visuals kind for write_scenes; past
plan_visuals jobs become write_scenes jobs, so their cost stays on record.

Revision ID: 25fb05fd9c3b
Revises: d13c41227992
Create Date: 2026-12-25 10:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "25fb05fd9c3b"
down_revision: str | Sequence[str] | None = "d13c41227992"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

JOB_KINDS = ["analyze_topic", "write_script", "render", "voiceover"]


def _swap_job_kinds(values: Sequence[str]) -> None:
    allowed = ", ".join(f"'{value}'" for value in values)
    # op.f(): the name is already final; the naming convention would prefix it again.
    op.drop_constraint(op.f("ck_jobs_job_kind"), "jobs", type_="check")
    op.create_check_constraint(op.f("ck_jobs_job_kind"), "jobs", f"kind IN ({allowed})")


def upgrade() -> None:
    op.add_column("scenes", sa.Column("visual_html", sa.Text(), nullable=True))
    for name, size in (("visual_key", 64), ("visual_writer", 80)):
        op.add_column(
            "scenes", sa.Column(name, sa.String(length=size), server_default="", nullable=False)
        )
    for name in ("visual_summary", "visual_note"):
        op.add_column("scenes", sa.Column(name, sa.Text(), server_default="", nullable=False))
    op.drop_column("scenes", "visual_hash")
    op.drop_column("scenes", "visual_plan")
    _swap_job_kinds([*JOB_KINDS, "plan_visuals", "write_scenes"])
    op.execute("UPDATE jobs SET kind = 'write_scenes' WHERE kind = 'plan_visuals'")
    _swap_job_kinds([*JOB_KINDS, "write_scenes"])


def downgrade() -> None:
    _swap_job_kinds([*JOB_KINDS, "plan_visuals", "write_scenes"])
    op.execute("UPDATE jobs SET kind = 'plan_visuals' WHERE kind = 'write_scenes'")
    _swap_job_kinds([*JOB_KINDS, "plan_visuals"])
    op.add_column(
        "scenes", sa.Column("visual_plan", postgresql.JSONB(astext_type=sa.Text()), nullable=True)
    )
    op.add_column(
        "scenes", sa.Column("visual_hash", sa.String(length=64), server_default="", nullable=False)
    )
    for name in ("visual_note", "visual_summary", "visual_writer", "visual_key", "visual_html"):
        op.drop_column("scenes", name)
