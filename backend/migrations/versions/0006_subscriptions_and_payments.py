"""Add subscriptions and payment_events tables (Module 17).

Revision ID: 0006_subscriptions_and_payments
Revises: 0005_organizations_and_audit_logs
Create Date: 2026-12-29
"""

from collections.abc import Sequence

from alembic import op

from app.core.database import Base
from app.models import billing  # noqa: F401

revision: str = "0006_subscriptions_and_payments"
down_revision: str | None = "0005_organizations_and_audit_logs"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    bind = op.get_bind()
    Base.metadata.create_all(
        bind=bind,
        tables=[billing.Subscription.__table__, billing.PaymentEvent.__table__],
    )


def downgrade() -> None:
    bind = op.get_bind()
    Base.metadata.drop_all(
        bind=bind,
        tables=[billing.PaymentEvent.__table__, billing.Subscription.__table__],
    )
