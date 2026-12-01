import os
import logging
from typing import Optional, BinaryIO
from botocore.exceptions import ClientError
import boto3
from app.config import settings

logger = logging.getLogger(__name__)


class StorageService:
    """Cloudflare R2 (S3-compatible) storage service for resume PDFs."""

    def __init__(self):
        self._client = None
        self._bucket = settings.r2_bucket_name

    @property
    def client(self):
        """Lazy initialization of R2 client."""
        if self._client is None and settings.r2_enabled:
            self._client = boto3.client(
                "s3",
                endpoint_url=settings.r2_endpoint_url,
                aws_access_key_id=settings.r2_access_key_id,
                aws_secret_access_key=settings.r2_secret_access_key,
                region_name="auto",
            )
        return self._client

    def is_enabled(self) -> bool:
        """Check if R2 storage is configured and enabled."""
        return settings.r2_enabled and self.client is not None

    def _get_object_key(self, user_id: str, filename: str) -> str:
        """Generate R2 object key: uploads/{user_id}/{uuid}.pdf"""
        import uuid
        ext = os.path.splitext(filename)[1].lower()
        safe_name = f"{uuid.uuid4().hex}{ext}"
        return f"uploads/{user_id}/{safe_name}"

    def upload_file(
        self,
        file_content: bytes,
        user_id: str,
        filename: str,
        content_type: str = "application/pdf",
    ) -> tuple[str, str]:
        """
        Upload file to R2.
        Returns: (object_key, public_url)
        """
        if not self.is_enabled():
            raise RuntimeError("R2 storage is not configured")

        object_key = self._get_object_key(user_id, filename)

        try:
            self.client.put_object(
                Bucket=self._bucket,
                Key=object_key,
                Body=file_content,
                ContentType=content_type,
            )
            logger.info(f"Uploaded file to R2: {object_key}")

            # Generate public URL if R2_PUBLIC_URL is configured
            public_url = ""
            if settings.r2_public_url:
                public_url = f"{settings.r2_public_url.rstrip('/')}/{object_key}"

            return object_key, public_url

        except ClientError as e:
            logger.error(f"R2 upload failed: {e}")
            raise RuntimeError(f"Failed to upload file to R2: {e}")

    def download_file(self, object_key: str) -> bytes:
        """Download file from R2."""
        if not self.is_enabled():
            raise RuntimeError("R2 storage is not configured")

        try:
            response = self.client.get_object(Bucket=self._bucket, Key=object_key)
            return response["Body"].read()
        except ClientError as e:
            logger.error(f"R2 download failed: {e}")
            raise RuntimeError(f"Failed to download file from R2: {e}")

    def delete_file(self, object_key: str) -> bool:
        """Delete file from R2."""
        if not self.is_enabled():
            logger.warning("R2 storage not configured, skipping delete")
            return False

        try:
            self.client.delete_object(Bucket=self._bucket, Key=object_key)
            logger.info(f"Deleted file from R2: {object_key}")
            return True
        except ClientError as e:
            logger.error(f"R2 delete failed: {e}")
            return False

    def generate_presigned_url(
        self, object_key: str, expiration: int = 600
    ) -> Optional[str]:
        """Generate a presigned URL for temporary access."""
        if not self.is_enabled():
            return None

        try:
            url = self.client.generate_presigned_url(
                "get_object",
                Params={"Bucket": self._bucket, "Key": object_key},
                ExpiresIn=expiration,
            )
            return url
        except ClientError as e:
            logger.error(f"R2 presigned URL generation failed: {e}")
            return None


# Global storage service instance
storage_service = StorageService()


def get_storage_service() -> StorageService:
    """Dependency injection for storage service."""
    return storage_service