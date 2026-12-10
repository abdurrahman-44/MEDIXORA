"""Object storage abstraction supporting S3-compatible buckets with local fallback."""

from pathlib import Path, PurePosixPath
from uuid import uuid4

from app.core.config import get_settings
from app.core.exceptions import DomainValidationError


class StorageService:
    """Safe document storage abstraction for prescriptions, QC records, and reports."""

    ALLOWED_EXTENSIONS: frozenset[str] = frozenset(
        {".pdf", ".png", ".jpg", ".jpeg", ".webp", ".csv", ".xlsx"}
    )

    def __init__(self) -> None:
        self.settings = get_settings()

    def _sanitize_key(self, namespace: str, filename: str) -> str:
        safe_namespace = PurePosixPath(namespace).name
        suffix = Path(filename).suffix.lower()
        if suffix not in self.ALLOWED_EXTENSIONS:
            raise DomainValidationError(
                f"Unsupported file extension '{suffix}'.",
                details={"allowed_extensions": sorted(self.ALLOWED_EXTENSIONS)},
            )
        return f"{safe_namespace}/{uuid4().hex}{suffix}"

    def save_bytes(self, namespace: str, filename: str, content: bytes) -> str:
        """Persist bytes into configured backend and return opaque storage key."""
        object_key = self._sanitize_key(namespace, filename)
        if self.settings.storage_backend == "local":
            base_dir = Path(self.settings.local_storage_path).resolve()
            target_path = (base_dir / object_key).resolve()
            if not str(target_path).startswith(str(base_dir)):
                raise DomainValidationError("Invalid storage object path.")
            target_path.parent.mkdir(parents=True, exist_ok=True)
            target_path.write_bytes(content)
            return object_key

        raise NotImplementedError(
            "S3 storage backend requires boto3 credentials configured via environment."
        )

    def read_bytes(self, object_key: str) -> bytes:
        """Retrieve file bytes from configured backend."""
        if self.settings.storage_backend == "local":
            base_dir = Path(self.settings.local_storage_path).resolve()
            target_path = (base_dir / object_key).resolve()
            if not str(target_path).startswith(str(base_dir)):
                raise DomainValidationError("Invalid storage object path.")
            return target_path.read_bytes()

        raise NotImplementedError(
            "S3 storage backend requires boto3 credentials configured via environment."
        )
