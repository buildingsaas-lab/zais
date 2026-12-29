"""shorts-only topics

A topic can ask for only stand-alone 9:16 shorts (`shorts_only`); its analysis decides the format
`shorts`. Its shorts have no parent, so their episode is unique in the topic, which the existing
partial index already covers. Downgrading deletes shorts-only topics, with their videos.

Revision ID: 2e1518529348
Revises: 8e0262e4c675
Create Date: 2026-12-29 09:45:30.188215

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "2e1518529348"
down_revision: str | Sequence[str] | None = "8e0262e4c675"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# op.f(): the name is already final; the naming convention would prefix it again.
FORMAT_CHECK = op.f("ck_topics_topic_format")


def upgrade() -> None:
    op.add_column(
        "topics",
        sa.Column("shorts_only", sa.Boolean(), server_default=sa.false(), nullable=False),
    )
    op.drop_constraint(FORMAT_CHECK, "topics", type_="check")
    op.create_check_constraint(FORMAT_CHECK, "topics", "format IN ('single', 'series', 'shorts')")


def downgrade() -> None:
    op.execute("DELETE FROM topics WHERE shorts_only OR format = 'shorts'")
    op.drop_constraint(FORMAT_CHECK, "topics", type_="check")
    op.create_check_constraint(FORMAT_CHECK, "topics", "format IN ('single', 'series')")
    op.drop_column("topics", "shorts_only")
