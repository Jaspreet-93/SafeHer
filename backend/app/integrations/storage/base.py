from abc import ABC, abstractmethod

from pydantic import BaseModel

ALLOWED_MIME_TYPES = frozenset(
    {
        "image/jpeg",
        "image/png",
        "image/webp",
        "application/pdf",
    }
)
MAX_ATTACHMENT_BYTES = 5 * 1024 * 1024  # 5 MB


class StorageResult(BaseModel):
    storage_key: str
    is_mock_storage: bool
    exif_stripped: bool
    malware_scan_status: str  # not_configured | pending | clean


class BaseStorageProvider(ABC):
    """Provider-independent private object storage abstraction."""

    @abstractmethod
    async def store_attachment_metadata(
        self,
        owner_id: str,
        report_id: str,
        sanitized_filename: str,
        content_type: str,
        size_bytes: int,
    ) -> StorageResult:
        raise NotImplementedError

    @abstractmethod
    async def delete_object(self, storage_key: str) -> None:
        raise NotImplementedError
