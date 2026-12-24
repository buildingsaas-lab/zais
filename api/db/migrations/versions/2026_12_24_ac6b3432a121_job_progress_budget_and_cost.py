"""job progress, budget and cost

Adds what a worker records while a job runs (progress, last finished step, spend, tokens, why
it stopped) and turns `jobs.kind` into a checked set of job kinds.

Revision ID: ac6b3432a121
Revises: 7e2508cc8bd1
Create Date: 2026-12-24 12:07:43.151447

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "ac6b3432a121"
down_revision: str | Sequence[str] | None = "7e2508cc8bd1"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

JOB_KINDS = ("analyze_topic", "render")
STOP_REASONS = ("done", "cancelled", "over_budget", "error")


def money() -> sa.Numeric[float]:
    return sa.Numeric(precision=10, scale=4, asdecimal=False)


def one_of(column: str, values: tuple[str, ...]) -> str:
    return f"{column} IN ({', '.join(repr(value) for value in values)})"


def upgrade() -> None:
    op.add_column(
        "jobs",
        sa.Column("params", postgresql.JSONB(), server_default="{}", nullable=False),
    )
    op.add_column("jobs", sa.Column("progress", sa.Double(), server_default="0", nullable=False))
    op.add_column("jobs", sa.Column("step", sa.String(length=64), nullable=True))
    op.add_column(
        "jobs", sa.Column("cancel_requested", sa.Boolean(), server_default="false", nullable=False)
    )
    op.add_column("jobs", sa.Column("budget_usd", money(), server_default="0", nullable=False))
    op.add_column("jobs", sa.Column("cost_usd", money(), server_default="0", nullable=False))
    op.add_column(
        "jobs", sa.Column("input_tokens", sa.Integer(), server_default="0", nullable=False)
    )
    op.add_column(
        "jobs", sa.Column("output_tokens", sa.Integer(), server_default="0", nullable=False)
    )
    op.add_column("jobs", sa.Column("stop_reason", sa.String(length=32), nullable=True))
    op.add_column("jobs", sa.Column("started_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("jobs", sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True))

    op.alter_column("jobs", "kind", existing_type=sa.String(length=64), type_=sa.String(length=32))
    op.create_check_constraint("job_kind", "jobs", one_of("kind", JOB_KINDS))
    op.create_check_constraint("stop_reason", "jobs", one_of("stop_reason", STOP_REASONS))


def downgrade() -> None:
    op.drop_constraint(op.f("ck_jobs_stop_reason"), "jobs", type_="check")
    op.drop_constraint(op.f("ck_jobs_job_kind"), "jobs", type_="check")
    op.alter_column("jobs", "kind", existing_type=sa.String(length=32), type_=sa.String(length=64))
    for column in (
        "finished_at",
        "started_at",
        "stop_reason",
        "output_tokens",
        "input_tokens",
        "cost_usd",
        "budget_usd",
        "cancel_requested",
        "step",
        "progress",
        "params",
    ):
        op.drop_column("jobs", column)
