"""shorts: video format and parent

A video is long (16:9) or a short (9:16) made from a long video: `format`, and `parent_id` for the
long video. Existing videos are long. A long video's episode stays unique in its topic; a short's
episode is its number under its long video, so the one unique constraint becomes two partial
unique indexes. Downgrading deletes the shorts.

Revision ID: 29eea3fbdecf
Revises: 25fb05fd9c3b
Create Date: 2026-12-25 14:53:14.912131

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "29eea3fbdecf"
down_revision: str | Sequence[str] | None = "25fb05fd9c3b"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "videos",
        sa.Column("format", sa.String(length=32), server_default="long", nullable=False),
    )
    # op.f(): the name is already final; the naming convention would prefix it again.
    op.create_check_constraint(
        op.f("ck_videos_video_format"), "videos", "format IN ('long', 'short')"
    )
    op.add_column("videos", sa.Column("parent_id", sa.Uuid(), nullable=True))
    op.create_foreign_key(
        op.f("fk_videos_parent_id_videos"),
        "videos",
        "videos",
        ["parent_id"],
        ["id"],
        ondelete="CASCADE",
    )
    op.drop_constraint(op.f("uq_videos_topic_id_episode"), "videos", type_="unique")
    op.create_index(
        "uq_videos_episode",
        "videos",
        ["topic_id", "episode"],
        unique=True,
        postgresql_where=sa.text("parent_id IS NULL"),
    )
    op.create_index(
        "uq_videos_short",
        "videos",
        ["parent_id", "episode"],
        unique=True,
        postgresql_where=sa.text("parent_id IS NOT NULL"),
    )


def downgrade() -> None:
    op.execute("DELETE FROM videos WHERE parent_id IS NOT NULL")
    op.drop_index("uq_videos_short", table_name="videos")
    op.drop_index("uq_videos_episode", table_name="videos")
    op.create_unique_constraint(
        op.f("uq_videos_topic_id_episode"), "videos", ["topic_id", "episode"]
    )
    op.drop_constraint(op.f("fk_videos_parent_id_videos"), "videos", type_="foreignkey")
    op.drop_column("videos", "parent_id")
    op.drop_constraint(op.f("ck_videos_video_format"), "videos", type_="check")
    op.drop_column("videos", "format")
