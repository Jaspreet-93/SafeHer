"""Add AI Assistant and Safety Automation tables (Modules 8 & 9).

Revision ID: 0003_assistant_and_automation
Revises: 0002_journey_and_timers
Create Date: 2026-12-29
"""

from collections.abc import Sequence

from alembic import op

from app.core.database import Base
from app.models import assistant  # noqa: F401

revision: str = "0003_assistant_and_automation"
down_revision: str | None = "0002_journey_and_timers"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    bind = op.get_bind()
    Base.metadata.create_all(
        bind=bind,
        tables=[
            assistant.AssistantConversation.__table__,
            assistant.AssistantMessage.__table__,
            assistant.AutomationRule.__table__,
            assistant.AutomationExecution.__table__,
        ],
    )


def downgrade() -> None:
    bind = op.get_bind()
    Base.metadata.drop_all(
        bind=bind,
        tables=[
            assistant.AutomationExecution.__table__,
            assistant.AutomationRule.__table__,
            assistant.AssistantMessage.__table__,
            assistant.AssistantConversation.__table__,
        ],
    )
