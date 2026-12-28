"""
Private Incident Reporting API — Module 10 (strictly owner-only)
"""

import uuid

from fastapi import APIRouter, Depends, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.security import get_current_active_user
from app.models.user import User
from app.schemas.incident_report import (
    IncidentAttachmentCreateRequest,
    IncidentAttachmentResponse,
    IncidentReportCreateRequest,
    IncidentReportResponse,
)
from app.services.incident_report_service import IncidentReportService

router = APIRouter(prefix="/incident-reports", tags=["Private Incident Reports"])


@router.post("", response_model=IncidentReportResponse, status_code=status.HTTP_201_CREATED)
async def create_incident_report(
    req: IncidentReportCreateRequest,
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db),
) -> IncidentReportResponse:
    report = await IncidentReportService.create_report(db, current_user, req)
    return IncidentReportResponse.model_validate(report)


@router.get("", response_model=list[IncidentReportResponse])
async def list_incident_reports(
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db),
) -> list[IncidentReportResponse]:
    rows = await IncidentReportService.list_reports(db, current_user.id)
    return [IncidentReportResponse.model_validate(r) for r in rows]


@router.get("/{report_id}", response_model=IncidentReportResponse)
async def get_incident_report(
    report_id: uuid.UUID,
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db),
) -> IncidentReportResponse:
    report = await IncidentReportService.get_report(db, current_user.id, report_id)
    return IncidentReportResponse.model_validate(report)


@router.post(
    "/{report_id}/attachments",
    response_model=IncidentAttachmentResponse,
    status_code=status.HTTP_201_CREATED,
)
async def add_incident_attachment(
    report_id: uuid.UUID,
    req: IncidentAttachmentCreateRequest,
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db),
) -> IncidentAttachmentResponse:
    att = await IncidentReportService.add_attachment(db, current_user.id, report_id, req)
    return IncidentAttachmentResponse.model_validate(att)


@router.delete("/{report_id}", status_code=status.HTTP_200_OK)
async def delete_incident_report(
    report_id: uuid.UUID,
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, str]:
    await IncidentReportService.delete_report(db, current_user.id, report_id)
    return {"status": "deleted", "message": "Private incident report and attachments deleted."}
