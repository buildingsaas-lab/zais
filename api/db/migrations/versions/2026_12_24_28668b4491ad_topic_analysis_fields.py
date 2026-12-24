"""topic analysis fields

What the person asks for (audience, target length) and what the topic analysis decides
(format, and the scored rubric as JSON).

Revision ID: 28668b4491ad
Revises: ac6b3432a121
Create Date: 2026-12-24 12:39:01.683191

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "28668b4491ad"
down_revision: str | Sequence[str] | None = "ac6b3432a121"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "topics",
        sa.Column(
            "audience", sa.String(length=100), server_default="Intermediate devs", nullable=False
        ),
    )
    op.add_column(
        "topics", sa.Column("target_minutes", sa.Integer(), server_default="25", nullable=False)
    )
    op.add_column(
        "topics",
        sa.Column(
            "format",
            sa.Enum(
                "single",
                "series",
                name="topic_format",
                native_enum=False,
                create_constraint=True,
                length=32,
            ),
            nullable=True,
        ),
    )
    op.add_column(
        "topics", sa.Column("decision", postgresql.JSONB(astext_type=sa.Text()), nullable=True)
    )


def downgrade() -> None:
    op.drop_column("topics", "decision")
    op.drop_column("topics", "format")
    op.drop_column("topics", "target_minutes")
    op.drop_column("topics", "audience")
