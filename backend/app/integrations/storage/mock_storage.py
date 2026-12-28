import uuid

from app.core.logging import logger
from app.integrations.storage.base import BaseStorageProvider, StorageResult


class MockStorageProvider(BaseStorageProvider):
    """
    [MOCK] Object Storage Provider for development & testing (Rule 5).
    Honesty guarantees:
      • NEVER claims EXIF stripping ran when Pillow is absent.
      • NEVER claims malware scanning ran (`not_configured`).
    """

    def __init__(self) -> None:
        self.deleted_keys: list[str] = []

    async def store_attachment_metadata(
        self,
        owner_id: str,
        report_id: str,
        sanitized_filename: str,
        content_type: str,  # noqa: ARG002
        size_bytes: int,  # noqa: ARG002
    ) -> StorageResult:
        key = f"mock-private/{owner_id}/{report_id}/{uuid.uuid4()}-{sanitized_filename}"
        logger.info(f"[MOCK STORAGE] Recorded attachment placeholder: {key}")
        return StorageResult(
            storage_key=key,
            is_mock_storage=True,
            exif_stripped=False,
            malware_scan_status="not_configured",
        )

    async def delete_object(self, storage_key: str) -> None:
        self.deleted_keys.append(storage_key)
        logger.info(f"[MOCK STORAGE] Deleted attachment placeholder: {storage_key}")


mock_storage_provider = MockStorageProvider()
