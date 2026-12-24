"""voiceover jobs and video voice settings

Jobs gain the voiceover kind (CHECK constraint swapped: enums are stored as text). Videos gain
their voice settings (provider, voice, speed, scene gap); empty means the defaults.

Revision ID: aa14d0e0a5a5
Revises: 150ec7982ff2
Create Date: 2026-12-24 21:05:18.300315

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "aa14d0e0a5a5"
down_revision: str | Sequence[str] | None = "150ec7982ff2"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

JOB_KINDS = ["analyze_topic", "write_script", "render"]


def _swap_job_kinds(values: Sequence[str]) -> None:
    allowed = ", ".join(f"'{value}'" for value in values)
    # op.f(): the name is already final; the naming convention would prefix it again.
    op.drop_constraint(op.f("ck_jobs_job_kind"), "jobs", type_="check")
    op.create_check_constraint(op.f("ck_jobs_job_kind"), "jobs", f"kind IN ({allowed})")


def upgrade() -> None:
    op.add_column(
        "videos",
        sa.Column(
            "voice_settings",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default="{}",
            nullable=False,
        ),
    )
    _swap_job_kinds([*JOB_KINDS, "voiceover"])


def downgrade() -> None:
    op.execute("DELETE FROM jobs WHERE kind = 'voiceover'")
    _swap_job_kinds(JOB_KINDS)
    op.drop_column("videos", "voice_settings")
