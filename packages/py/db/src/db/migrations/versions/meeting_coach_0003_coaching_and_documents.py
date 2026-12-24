"""coaching profiles, recording consent and professional documents

Revision ID: meeting_coach_0003
Revises: meeting_coach_0002
Create Date: 2026-12-24

"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "meeting_coach_0003"
down_revision: str | Sequence[str] | None = "meeting_coach_0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "meetings",
        sa.Column("coaching_profile", sa.String(length=30), server_default="general", nullable=False),
    )
    op.add_column(
        "meetings",
        sa.Column("recording_consent", sa.Boolean(), server_default=sa.false(), nullable=False),
    )
    op.add_column("meetings", sa.Column("consent_given_at", sa.DateTime(timezone=True), nullable=True))
    op.create_table(
        "documents",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("owner_id", sa.String(length=255), nullable=False),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_documents_owner_id", "documents", ["owner_id"])


def downgrade() -> None:
    op.drop_index("ix_documents_owner_id", table_name="documents")
    op.drop_table("documents")
    op.drop_column("meetings", "consent_given_at")
    op.drop_column("meetings", "recording_consent")
    op.drop_column("meetings", "coaching_profile")
