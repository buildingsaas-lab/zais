"""script scenes, write_script jobs, review stop

Scenes gain their outline section, a title, on-screen headline, visual, claims and flagged
sentences. Jobs gain the write_script kind and the review stop reason (CHECK constraints swapped:
enums are stored as text).

Revision ID: 150ec7982ff2
Revises: e55a5fd5fa95
Create Date: 2026-12-24 14:57:03.381682

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "150ec7982ff2"
down_revision: str | Sequence[str] | None = "e55a5fd5fa95"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _swap_check(name: str, table: str, column: str, values: Sequence[str]) -> None:
    allowed = ", ".join(f"'{value}'" for value in values)
    # op.f(): the name is already final; the naming convention would prefix it again.
    op.drop_constraint(op.f(name), table, type_="check")
    op.create_check_constraint(op.f(name), table, f"{column} IN ({allowed})")


JOB_KINDS = ["analyze_topic", "render"]
STOP_REASONS = ["done", "cancelled", "over_budget", "error"]
VISUALS = ["title_card", "code", "diagram", "chart", "screen"]


def upgrade() -> None:
    op.add_column("scenes", sa.Column("section", sa.String(), server_default="", nullable=False))
    op.add_column("scenes", sa.Column("title", sa.String(), server_default="", nullable=False))
    op.add_column(
        "scenes", sa.Column("on_screen_text", sa.String(), server_default="", nullable=False)
    )
    op.add_column(
        "scenes",
        sa.Column("visual", sa.String(length=32), server_default="title_card", nullable=False),
    )
    allowed = ", ".join(f"'{visual}'" for visual in VISUALS)
    op.create_check_constraint(op.f("ck_scenes_scene_visual"), "scenes", f"visual IN ({allowed})")
    op.add_column(
        "scenes",
        sa.Column(
            "claims", postgresql.JSONB(astext_type=sa.Text()), server_default="[]", nullable=False
        ),
    )
    op.add_column(
        "scenes",
        sa.Column("flagged_sentences", sa.ARRAY(sa.Text()), server_default="{}", nullable=False),
    )
    _swap_check("ck_jobs_job_kind", "jobs", "kind", [*JOB_KINDS, "write_script"])
    _swap_check("ck_jobs_stop_reason", "jobs", "stop_reason", [*STOP_REASONS, "review"])


def downgrade() -> None:
    op.execute("DELETE FROM jobs WHERE kind = 'write_script'")
    op.execute("UPDATE jobs SET stop_reason = NULL WHERE stop_reason = 'review'")
    _swap_check("ck_jobs_stop_reason", "jobs", "stop_reason", STOP_REASONS)
    _swap_check("ck_jobs_job_kind", "jobs", "kind", JOB_KINDS)
    op.drop_column("scenes", "flagged_sentences")
    op.drop_column("scenes", "claims")
    op.drop_constraint(op.f("ck_scenes_scene_visual"), "scenes", type_="check")
    op.drop_column("scenes", "visual")
    op.drop_column("scenes", "on_screen_text")
    op.drop_column("scenes", "title")
    op.drop_column("scenes", "section")
