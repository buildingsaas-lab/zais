"""logos

Logos a creator uploads, for a video's top-right corner. At most one is the default (a partial
unique index); with none, videos show the brand's built-in mark. Which logo a video shows is in
its `render_settings`, so videos need no new column.

Revision ID: 8e0262e4c675
Revises: 29eea3fbdecf
Create Date: 2026-12-25 18:20:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "8e0262e4c675"
down_revision: str | Sequence[str] | None = "29eea3fbdecf"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "logos",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("name", sa.String(), nullable=False),
        sa.Column("file_hash", sa.String(length=64), nullable=False),
        sa.Column("object_key", sa.String(), nullable=False),
        sa.Column("content_type", sa.String(length=32), nullable=False),
        sa.Column("is_default", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_logos")),
        sa.UniqueConstraint("file_hash", name=op.f("uq_logos_file_hash")),
    )
    op.create_index(
        "uq_logos_default",
        "logos",
        ["is_default"],
        unique=True,
        postgresql_where=sa.text("is_default"),
    )


def downgrade() -> None:
    op.drop_index("uq_logos_default", table_name="logos")
    op.drop_table("logos")
