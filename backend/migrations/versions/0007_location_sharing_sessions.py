"""Add standalone location_sharing_sessions and access logs (Module 4).

Revision ID: 0007_location_sharing_sessions
Revises: 0006_subscriptions_and_payments
Create Date: 2026-12-29
"""

from collections.abc import Sequence

from alembic import op

from app.core.database import Base
from app.models import location_share  # noqa: F401

revision: str = "0007_location_sharing_sessions"
down_revision: str | None = "0006_subscriptions_and_payments"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    bind = op.get_bind()
    Base.metadata.create_all(
        bind=bind,
        tables=[
            location_share.LocationSharingSession.__table__,
            location_share.LocationShareAccessLog.__table__,
        ],
    )


def downgrade() -> None:
    bind = op.get_bind()
    Base.metadata.drop_all(
        bind=bind,
        tables=[
            location_share.LocationShareAccessLog.__table__,
            location_share.LocationSharingSession.__table__,
        ],
    )
