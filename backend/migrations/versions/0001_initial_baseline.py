"""Initial baseline schema for SafeHer (PostgreSQL + PostGIS ready).

Revision ID: 0001_initial_baseline
Revises: None
Create Date: 2026-12-28

Creates the full baseline schema matching SQLAlchemy ORM metadata as of Phase 6.
On PostgreSQL, enables the PostGIS extension if available.
"""

from collections.abc import Sequence

from alembic import op

from app.core.database import Base
from app.models import (  # noqa: F401
    community,
    consent,
    contact,
    incident,
    location,
    place,
    session,
    user,
)

revision: str = "0001_initial_baseline"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        op.execute("CREATE EXTENSION IF NOT EXISTS postgis")
    Base.metadata.create_all(bind=bind)


def downgrade() -> None:
    bind = op.get_bind()
    Base.metadata.drop_all(bind=bind)
