"""meeting coach owners

Revision ID: meeting_coach_0002
Revises: meeting_coach_0001
Create Date: 2026-12-24

"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "meeting_coach_0002"
down_revision: str | Sequence[str] | None = "meeting_coach_0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("meetings", sa.Column("owner_id", sa.String(length=255), nullable=True))
    op.execute(
        sa.text(
            "UPDATE meetings SET owner_id = 'legacy-unowned-' || CAST(id AS TEXT) WHERE owner_id IS NULL"
        )
    )
    op.alter_column("meetings", "owner_id", existing_type=sa.String(length=255), nullable=False)
    op.create_index("ix_meetings_owner_id", "meetings", ["owner_id"])


def downgrade() -> None:
    op.drop_index("ix_meetings_owner_id", table_name="meetings")
    op.drop_column("meetings", "owner_id")
