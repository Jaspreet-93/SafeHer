"""Add optional custom message column to location_sharing_sessions.

Revision ID: 0010_location_share_message
Revises: 0009_auth_tokens_and_erasure
Create Date: 2026-12-31
"""

import sqlalchemy as sa
from alembic import op

revision = "0010_location_share_message"
down_revision = "0009_auth_tokens_and_erasure"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "location_sharing_sessions",
        sa.Column("message", sa.String(length=500), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("location_sharing_sessions", "message")
