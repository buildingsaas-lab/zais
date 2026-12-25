"""visual plans, render settings and plan_visuals jobs

Scenes gain their visual plan (what is on screen, graph/schemas.py SceneVisualPlan) and the
narration hash it was planned from. Videos gain their render settings; empty means the defaults.
Jobs gain the plan_visuals kind (CHECK constraint swapped: enums are stored as text).

Revision ID: d13c41227992
Revises: aa14d0e0a5a5
Create Date: 2026-12-24 22:23:22.037275

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "d13c41227992"
down_revision: str | Sequence[str] | None = "aa14d0e0a5a5"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

JOB_KINDS = ["analyze_topic", "write_script", "render", "voiceover"]


def _swap_job_kinds(values: Sequence[str]) -> None:
    allowed = ", ".join(f"'{value}'" for value in values)
    # op.f(): the name is already final; the naming convention would prefix it again.
    op.drop_constraint(op.f("ck_jobs_job_kind"), "jobs", type_="check")
    op.create_check_constraint(op.f("ck_jobs_job_kind"), "jobs", f"kind IN ({allowed})")


def upgrade() -> None:
    op.add_column(
        "scenes", sa.Column("visual_plan", postgresql.JSONB(astext_type=sa.Text()), nullable=True)
    )
    op.add_column(
        "scenes", sa.Column("visual_hash", sa.String(length=64), server_default="", nullable=False)
    )
    op.add_column(
        "videos",
        sa.Column(
            "render_settings",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default="{}",
            nullable=False,
        ),
    )
    _swap_job_kinds([*JOB_KINDS, "plan_visuals"])


def downgrade() -> None:
    op.execute("DELETE FROM jobs WHERE kind = 'plan_visuals'")
    _swap_job_kinds(JOB_KINDS)
    op.drop_column("videos", "render_settings")
    op.drop_column("scenes", "visual_hash")
    op.drop_column("scenes", "visual_plan")
