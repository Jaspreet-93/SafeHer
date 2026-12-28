"""Add Journey Guardian and Safety Timer tables (Modules 5 & 6).

Revision ID: 0002_journey_and_timers
Revises: 0001_initial_baseline
Create Date: 2026-12-29
"""

from collections.abc import Sequence

from alembic import op

from app.core.database import Base
from app.models import guardian  # noqa: F401

revision: str = "0002_journey_and_timers"
down_revision: str | None = "0001_initial_baseline"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    bind = op.get_bind()
    Base.metadata.create_all(
        bind=bind,
        tables=[
            guardian.Journey.__table__,
            guardian.JourneyParticipant.__table__,
            guardian.JourneyCheckin.__table__,
            guardian.SafetyTimer.__table__,
            guardian.SafetyTimerContact.__table__,
        ],
    )


def downgrade() -> None:
    bind = op.get_bind()
    Base.metadata.drop_all(
        bind=bind,
        tables=[
            guardian.SafetyTimerContact.__table__,
            guardian.SafetyTimer.__table__,
            guardian.JourneyCheckin.__table__,
            guardian.JourneyParticipant.__table__,
            guardian.Journey.__table__,
        ],
    )
