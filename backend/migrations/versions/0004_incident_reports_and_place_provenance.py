"""Add private incident reports and SafePlace provenance columns (Modules 10 & 11).

Revision ID: 0004_incident_reports_and_place_provenance
Revises: 0003_assistant_and_automation
Create Date: 2026-12-29
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

from app.core.database import Base
from app.models import incident_report  # noqa: F401

revision: str = "0004_incident_reports_and_place_provenance"
down_revision: str | None = "0003_assistant_and_automation"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    bind = op.get_bind()
    Base.metadata.create_all(
        bind=bind,
        tables=[
            incident_report.IncidentReport.__table__,
            incident_report.IncidentReportAttachment.__table__,
        ],
    )
    op.add_column(
        "safe_places",
        sa.Column("source", sa.String(128), nullable=False, server_default="dev_seed_unverified"),
    )
    op.add_column("safe_places", sa.Column("external_id", sa.String(128), nullable=True))
    op.add_column(
        "safe_places",
        sa.Column("last_verified_at", sa.DateTime(timezone=True), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("safe_places", "last_verified_at")
    op.drop_column("safe_places", "external_id")
    op.drop_column("safe_places", "source")
    bind = op.get_bind()
    Base.metadata.drop_all(
        bind=bind,
        tables=[
            incident_report.IncidentReportAttachment.__table__,
            incident_report.IncidentReport.__table__,
        ],
    )
