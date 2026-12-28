"""Add organizations, organization_members (with Postgres RLS), and audit_logs.

Revision ID: 0005_organizations_and_audit_logs
Revises: 0004_incident_reports_and_place_provenance
Create Date: 2026-12-29
"""

from collections.abc import Sequence

from alembic import op

from app.core.database import Base
from app.models import organization  # noqa: F401

revision: str = "0005_organizations_and_audit_logs"
down_revision: str | None = "0004_incident_reports_and_place_provenance"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    bind = op.get_bind()
    Base.metadata.create_all(
        bind=bind,
        tables=[
            organization.Organization.__table__,
            organization.OrganizationMember.__table__,
            organization.AuditLog.__table__,
        ],
    )
    if bind.dialect.name == "postgresql":
        # Defense-in-depth Row-Level Security on tenant member rows
        op.execute("ALTER TABLE organization_members ENABLE ROW LEVEL SECURITY")
        op.execute(
            """
            CREATE POLICY org_members_tenant_isolation ON organization_members
            USING (
                current_setting('app.current_org_id', true) IS NULL
                OR org_id::text = current_setting('app.current_org_id', true)
            )
            """
        )


def downgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        op.execute("DROP POLICY IF EXISTS org_members_tenant_isolation ON organization_members")
        op.execute("ALTER TABLE organization_members DISABLE ROW LEVEL SECURITY")
    Base.metadata.drop_all(
        bind=bind,
        tables=[
            organization.AuditLog.__table__,
            organization.OrganizationMember.__table__,
            organization.Organization.__table__,
        ],
    )
