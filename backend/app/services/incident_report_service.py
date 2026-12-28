import os
import re
import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.errors import NotFoundException, ValidationException
from app.integrations.storage.base import ALLOWED_MIME_TYPES, MAX_ATTACHMENT_BYTES
from app.integrations.storage.mock_storage import mock_storage_provider
from app.models.incident_report import IncidentReport, IncidentReportAttachment
from app.models.user import User
from app.schemas.incident_report import (
    IncidentAttachmentCreateRequest,
    IncidentReportCreateRequest,
)

_SAFE_NAME_RE = re.compile(r"[^a-zA-Z0-9._\-]")


def sanitize_filename(raw_name: str) -> str:
    """Strips directory traversal paths and unsafe characters."""
    base = os.path.basename(raw_name.replace("\\", "/")).strip()
    cleaned = _SAFE_NAME_RE.sub("_", base)
    return cleaned[:120] or "attachment"


class IncidentReportService:
    @staticmethod
    async def create_report(
        db: AsyncSession, user: User, req: IncidentReportCreateRequest
    ) -> IncidentReport:
        now = datetime.now(timezone.utc)
        retention_dt = (
            now + timedelta(days=req.retention_days) if req.retention_days is not None else None
        )
        report = IncidentReport(
            user_id=user.id,
            category=req.category,
            title=req.title.strip(),
            description=req.description.strip(),
            incident_occurred_at=req.incident_occurred_at,
            latitude=req.latitude,
            longitude=req.longitude,
            location_label=req.location_label.strip() if req.location_label else None,
            retention_delete_after=retention_dt,
            created_at=now,
            updated_at=now,
        )
        db.add(report)
        await db.commit()
        return await IncidentReportService.get_report(db, user.id, report.id)

    @staticmethod
    async def list_reports(db: AsyncSession, user_id: uuid.UUID) -> list[IncidentReport]:
        res = await db.execute(
            select(IncidentReport)
            .where(IncidentReport.user_id == user_id)
            .options(selectinload(IncidentReport.attachments))
            .order_by(IncidentReport.created_at.desc())
            .limit(100)
        )
        return list(res.scalars().all())

    @staticmethod
    async def get_report(
        db: AsyncSession, user_id: uuid.UUID, report_id: uuid.UUID
    ) -> IncidentReport:
        res = await db.execute(
            select(IncidentReport)
            .where(IncidentReport.id == report_id, IncidentReport.user_id == user_id)
            .options(selectinload(IncidentReport.attachments))
        )
        report = res.scalar_one_or_none()
        if not report:
            raise NotFoundException("Incident report not found")
        return report

    @staticmethod
    async def add_attachment(
        db: AsyncSession,
        user_id: uuid.UUID,
        report_id: uuid.UUID,
        req: IncidentAttachmentCreateRequest,
    ) -> IncidentReportAttachment:
        report = await IncidentReportService.get_report(db, user_id, report_id)

        if req.content_type not in ALLOWED_MIME_TYPES:
            raise ValidationException(
                f"Unsupported attachment type '{req.content_type}'. Allowed: {sorted(ALLOWED_MIME_TYPES)}"
            )
        if req.size_bytes > MAX_ATTACHMENT_BYTES:
            raise ValidationException(
                f"Attachment exceeds max size limit ({MAX_ATTACHMENT_BYTES} bytes)."
            )

        safe_name = sanitize_filename(req.filename)
        storage_res = await mock_storage_provider.store_attachment_metadata(
            owner_id=str(user_id),
            report_id=str(report.id),
            sanitized_filename=safe_name,
            content_type=req.content_type,
            size_bytes=req.size_bytes,
        )

        attachment = IncidentReportAttachment(
            report_id=report.id,
            user_id=user_id,
            original_filename=safe_name,
            content_type=req.content_type,
            size_bytes=req.size_bytes,
            storage_key=storage_res.storage_key,
            is_mock_storage=storage_res.is_mock_storage,
            exif_stripped=storage_res.exif_stripped,
            malware_scan_status=storage_res.malware_scan_status,
        )
        db.add(attachment)
        await db.commit()
        await db.refresh(attachment)
        return attachment

    @staticmethod
    async def delete_report(
        db: AsyncSession, user_id: uuid.UUID, report_id: uuid.UUID
    ) -> None:
        report = await IncidentReportService.get_report(db, user_id, report_id)
        for att in list(report.attachments):
            await mock_storage_provider.delete_object(att.storage_key)
        await db.delete(report)
        await db.commit()
