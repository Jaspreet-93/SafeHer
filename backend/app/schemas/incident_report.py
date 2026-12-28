import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

IncidentReportCategory = Literal[
    "harassment",
    "stalking",
    "assault",
    "unsafe_transport",
    "workplace",
    "online_abuse",
    "other",
]


class IncidentReportCreateRequest(BaseModel):
    category: IncidentReportCategory
    title: str = Field(min_length=4, max_length=160)
    description: str = Field(min_length=10, max_length=5000)
    incident_occurred_at: datetime
    latitude: float | None = Field(default=None, ge=-90.0, le=90.0)
    longitude: float | None = Field(default=None, ge=-180.0, le=180.0)
    location_label: str | None = Field(default=None, max_length=255)
    retention_days: int | None = Field(default=None, ge=7, le=1825)


class IncidentAttachmentCreateRequest(BaseModel):
    filename: str = Field(min_length=1, max_length=255)
    content_type: str = Field(min_length=3, max_length=128)
    size_bytes: int = Field(gt=0)


class IncidentAttachmentResponse(BaseModel):
    id: uuid.UUID
    original_filename: str
    content_type: str
    size_bytes: int
    storage_key: str
    is_mock_storage: bool
    exif_stripped: bool
    malware_scan_status: str
    created_at: datetime

    model_config = {"from_attributes": True}


class IncidentReportResponse(BaseModel):
    id: uuid.UUID
    category: str
    title: str
    description: str
    incident_occurred_at: datetime
    latitude: float | None
    longitude: float | None
    location_label: str | None
    retention_delete_after: datetime | None
    created_at: datetime
    updated_at: datetime
    attachments: list[IncidentAttachmentResponse] = []

    model_config = {"from_attributes": True}
