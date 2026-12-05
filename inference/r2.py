"""Private R2 storage for generated images."""

from __future__ import annotations

import hashlib
import os
import re
from collections.abc import Mapping
from typing import TYPE_CHECKING
from uuid import UUID

import boto3
from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError

if TYPE_CHECKING:
    from mypy_boto3_s3 import S3Client

URL_TTL_SECONDS = 300
R2_ENV = ("R2_ACCOUNT_ID", "R2_ACCESS_KEY_ID", "R2_SECRET_ACCESS_KEY", "R2_BUCKET_NAME")


def image_key(job_id: UUID) -> str:
    return f"images/{job_id}.png"


def video_key(job_id: UUID) -> str:
    return f"videos/{job_id}.mp4"


class R2Storage:
    def __init__(self, client: S3Client, bucket: str, endpoint: str) -> None:
        self.client = client
        self.bucket = bucket
        self.endpoint = endpoint

    @classmethod
    def from_env(cls) -> R2Storage:
        missing = [name for name in R2_ENV if not os.getenv(name)]
        if missing:
            raise ValueError(f"Missing R2 settings: {', '.join(missing)}")
        account_id, access_key, secret_key, bucket = (os.environ[name] for name in R2_ENV)
        if not re.fullmatch(r"[a-f0-9]{32}", account_id):
            raise ValueError("R2_ACCOUNT_ID must be a 32-character hex account ID.")
        if not re.fullmatch(r"[a-z0-9][a-z0-9-]{1,61}[a-z0-9]", bucket):
            raise ValueError("R2_BUCKET_NAME must be a valid R2 bucket name.")
        endpoint = f"https://{account_id}.r2.cloudflarestorage.com"
        client = boto3.client(
            "s3",
            endpoint_url=endpoint,
            region_name="auto",
            aws_access_key_id=access_key,
            aws_secret_access_key=secret_key,
            config=Config(
                signature_version="s3v4",
                s3={"addressing_style": "path"},
                retries={"mode": "standard", "total_max_attempts": 3},
                connect_timeout=5,
                read_timeout=15,
                request_checksum_calculation="when_required",
                response_checksum_validation="when_required",
            ),
        )
        return cls(client, bucket, endpoint)

    def upload_image(self, job_id: UUID, png: bytes, metadata: Mapping[str, str]) -> str:
        return self._upload(image_key(job_id), "image/png", png, metadata)

    def upload_video(self, job_id: UUID, mp4: bytes, metadata: Mapping[str, str]) -> str:
        return self._upload(video_key(job_id), "video/mp4", mp4, metadata)

    def _upload(self, key: str, content_type: str, data: bytes, metadata: Mapping[str, str]) -> str:
        """Create one object per job and reconcile a repeated PUT of identical bytes."""
        media = content_type.split("/")[0]
        digest = hashlib.sha256(data).hexdigest()
        try:
            self.client.put_object(
                Bucket=self.bucket,
                Key=key,
                Body=data,
                ContentType=content_type,
                IfNoneMatch="*",
                Metadata={**metadata, "sha256": digest},
            )
        except ClientError as error:
            if error.response["ResponseMetadata"].get("HTTPStatusCode") != 412:
                raise RuntimeError(f"R2 {media} upload failed.") from None
            try:
                existing = self.client.head_object(Bucket=self.bucket, Key=key)
            except (ClientError, BotoCoreError):
                raise RuntimeError(f"R2 could not verify the existing {media}.") from None
            if existing.get("Metadata", {}).get("sha256") != digest:
                raise FileExistsError(
                    f"The R2 job key already contains a different {media}."
                ) from None
        except BotoCoreError:
            raise RuntimeError(f"R2 {media} upload could not be confirmed.") from None
        return key

    def presign_image(self, job_id: UUID, *, download: bool = False) -> str:
        return self.presign(image_key(job_id), download=download)

    def presign(self, key: str, *, download: bool = False) -> str:
        params = {"Bucket": self.bucket, "Key": key}
        if download:
            params["ResponseContentDisposition"] = f'attachment; filename="{key.split("/")[-1]}"'
        return self.client.generate_presigned_url(
            "get_object",
            Params=params,
            ExpiresIn=URL_TTL_SECONDS,
        )

    def unsigned_image_url(self, job_id: UUID) -> str:
        return f"{self.endpoint}/{self.bucket}/{image_key(job_id)}"
