"""Object storage abstraction supporting S3-compatible buckets (AWS S3 / MinIO / R2) with local fallback."""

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

    def _build_s3_client(self):
        import boto3

        if not self.settings.s3_access_key or not self.settings.s3_secret_key:
            raise DomainValidationError(
                "S3 storage backend requires S3_ACCESS_KEY and S3_SECRET_KEY environment variables."
            )
        return boto3.client(
            "s3",
            endpoint_url=self.settings.s3_endpoint_url,
            aws_access_key_id=self.settings.s3_access_key,
            aws_secret_access_key=self.settings.s3_secret_key,
            region_name=self.settings.s3_region,
        )

    def save_bytes(
        self,
        namespace: str,
        filename: str,
        content: bytes,
        *,
        content_type: str = "application/octet-stream",
    ) -> str:
        """Persist bytes into configured backend (local or S3-compatible) and return storage key."""
        object_key = self._sanitize_key(namespace, filename)
        if self.settings.storage_backend == "local":
            base_dir = Path(self.settings.local_storage_path).resolve()
            target_path = (base_dir / object_key).resolve()
            if not str(target_path).startswith(str(base_dir)):
                raise DomainValidationError("Invalid storage object path.")
            target_path.parent.mkdir(parents=True, exist_ok=True)
            target_path.write_bytes(content)
            return object_key

        client = self._build_s3_client()
        client.put_object(
            Bucket=self.settings.s3_bucket_name,
            Key=object_key,
            Body=content,
            ContentType=content_type,
        )
        return object_key

    def read_bytes(self, object_key: str) -> bytes:
        """Retrieve file bytes from configured backend."""
        if self.settings.storage_backend == "local":
            base_dir = Path(self.settings.local_storage_path).resolve()
            target_path = (base_dir / object_key).resolve()
            if not str(target_path).startswith(str(base_dir)):
                raise DomainValidationError("Invalid storage object path.")
            return target_path.read_bytes()

        client = self._build_s3_client()
        response = client.get_object(
            Bucket=self.settings.s3_bucket_name,
            Key=object_key,
        )
        return response["Body"].read()

    def delete_object(self, object_key: str) -> None:
        """Delete an object from configured storage backend."""
        if self.settings.storage_backend == "local":
            base_dir = Path(self.settings.local_storage_path).resolve()
            target_path = (base_dir / object_key).resolve()
            if not str(target_path).startswith(str(base_dir)):
                raise DomainValidationError("Invalid storage object path.")
            if target_path.exists():
                target_path.unlink()
            return

        client = self._build_s3_client()
        client.delete_object(Bucket=self.settings.s3_bucket_name, Key=object_key)
