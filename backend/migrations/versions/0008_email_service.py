"""Add email delivery logs, suppressions, and webhook event tables.

Revision ID: 0008_email_service
Revises: 0007_location_sharing_sessions
Create Date: 2026-12-30
"""

import sqlalchemy as sa
from alembic import op

from app.models.user import GUID

revision = "0008_email_service"
down_revision = "0007_location_sharing_sessions"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "email_delivery_logs",
        sa.Column("id", GUID(), nullable=False),
        sa.Column("idempotency_key", sa.String(length=160), nullable=False),
        sa.Column("template_key", sa.String(length=64), nullable=False),
        sa.Column("language", sa.String(length=8), nullable=False, server_default="en"),
        sa.Column("provider", sa.String(length=64), nullable=False),
        sa.Column("provider_message_id", sa.String(length=192), nullable=True),
        sa.Column("recipient_email", sa.String(length=255), nullable=False),
        sa.Column("subject", sa.String(length=255), nullable=False),
        sa.Column("html_body", sa.Text(), nullable=False),
        sa.Column("text_body", sa.Text(), nullable=True),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="queued"),
        sa.Column("bounce_type", sa.String(length=16), nullable=True),
        sa.Column("retry_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("max_retries", sa.Integer(), nullable=False, server_default="3"),
        sa.Column("next_retry_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_error", sa.Text(), nullable=True),
        sa.Column("related_entity_type", sa.String(length=64), nullable=True),
        sa.Column("related_entity_id", sa.String(length=64), nullable=True),
        sa.Column("sent_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("delivered_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("idempotency_key"),
    )
    op.create_index("ix_email_delivery_logs_idempotency_key", "email_delivery_logs", ["idempotency_key"], unique=True)
    op.create_index("ix_email_delivery_logs_template_key", "email_delivery_logs", ["template_key"])
    op.create_index("ix_email_delivery_logs_provider_message_id", "email_delivery_logs", ["provider_message_id"])
    op.create_index("ix_email_delivery_logs_recipient_email", "email_delivery_logs", ["recipient_email"])
    op.create_index("ix_email_delivery_logs_status", "email_delivery_logs", ["status"])

    op.create_table(
        "email_suppressions",
        sa.Column("id", GUID(), nullable=False),
        sa.Column("email", sa.String(length=255), nullable=False),
        sa.Column("reason", sa.String(length=32), nullable=False),
        sa.Column("source_provider", sa.String(length=64), nullable=True),
        sa.Column("source_event_id", sa.String(length=192), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("lifted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("lifted_reason", sa.String(length=255), nullable=True),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("email"),
    )
    op.create_index("ix_email_suppressions_email", "email_suppressions", ["email"], unique=True)

    op.create_table(
        "email_webhook_events",
        sa.Column("id", GUID(), nullable=False),
        sa.Column("provider", sa.String(length=64), nullable=False),
        sa.Column("provider_event_id", sa.String(length=192), nullable=False),
        sa.Column("event_type", sa.String(length=32), nullable=False),
        sa.Column("recipient_email", sa.String(length=255), nullable=True),
        sa.Column("provider_message_id", sa.String(length=192), nullable=True),
        sa.Column("payload_json", sa.Text(), nullable=True),
        sa.Column("processed_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("provider_event_id"),
    )
    op.create_index("ix_email_webhook_events_provider_event_id", "email_webhook_events", ["provider_event_id"], unique=True)
    op.create_index("ix_email_webhook_events_provider_message_id", "email_webhook_events", ["provider_message_id"])


def downgrade() -> None:
    op.drop_table("email_webhook_events")
    op.drop_table("email_suppressions")
    op.drop_table("email_delivery_logs")
