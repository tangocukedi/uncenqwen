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
        """Create one object per job and reconcile a repeated PUT of identical bytes."""
        key = image_key(job_id)
        digest = hashlib.sha256(png).hexdigest()
        try:
            self.client.put_object(
                Bucket=self.bucket,
                Key=key,
                Body=png,
                ContentType="image/png",
                IfNoneMatch="*",
                Metadata={**metadata, "sha256": digest},
            )
        except ClientError as error:
            if error.response["ResponseMetadata"].get("HTTPStatusCode") != 412:
                raise RuntimeError("R2 image upload failed.") from None
            try:
                existing = self.client.head_object(Bucket=self.bucket, Key=key)
            except (ClientError, BotoCoreError):
                raise RuntimeError("R2 could not verify the existing image.") from None
            if existing.get("Metadata", {}).get("sha256") != digest:
                raise FileExistsError(
                    "The R2 job key already contains a different image."
                ) from None
        except BotoCoreError:
            raise RuntimeError("R2 image upload could not be confirmed.") from None
        return key

    def presign_image(self, job_id: UUID, *, download: bool = False) -> str:
        params = {"Bucket": self.bucket, "Key": image_key(job_id)}
        if download:
            params["ResponseContentDisposition"] = f'attachment; filename="{job_id}.png"'
        return self.client.generate_presigned_url(
            "get_object",
            Params=params,
            ExpiresIn=URL_TTL_SECONDS,
        )

    def unsigned_image_url(self, job_id: UUID) -> str:
        return f"{self.endpoint}/{self.bucket}/{image_key(job_id)}"
