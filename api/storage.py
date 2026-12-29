"""The media store: voiceover clips, renders and logos now, library media later. S3, served by
RustFS locally. Objects are named by what they hold (e.g. `clips/<cache key>.wav`), so writing the
same thing twice is harmless."""

import asyncio
from pathlib import Path
from typing import Protocol

import boto3
from botocore.config import Config

from api.config import Settings

# How long a playback link works; pages are made fresh on each visit.
LINK_SECONDS = 3600


class MediaStore(Protocol):
    async def put(self, key: str, data: bytes, content_type: str) -> None: ...

    async def put_file(self, key: str, path: Path, content_type: str) -> None:
        """Upload a file in parts, without reading it into memory (a render is large)."""
        ...

    async def get(self, key: str, path: Path) -> None:
        """Download an object into a file."""
        ...

    def link(self, key: str) -> str:
        """A URL the browser can play or download the object from, for a limited time."""
        ...

    async def delete(self, key: str) -> None:
        """Remove an object; one that isn't there is fine."""
        ...


class S3Store:
    def __init__(self, url: str, access_key: str, secret_key: str, bucket: str) -> None:
        self.bucket = bucket
        self._client = boto3.client(
            "s3",
            endpoint_url=url,
            aws_access_key_id=access_key,
            aws_secret_access_key=secret_key,
            region_name="us-east-1",  # RustFS ignores it; boto3 needs one to sign
            # Path-style URLs (host/bucket/key): RustFS has no per-bucket hostnames.
            config=Config(signature_version="s3v4", s3={"addressing_style": "path"}),
        )

    @classmethod
    def from_settings(cls, settings: Settings) -> "S3Store":
        return cls(
            settings.s3_url, settings.s3_access_key, settings.s3_secret_key, settings.s3_bucket
        )

    async def put(self, key: str, data: bytes, content_type: str) -> None:
        # boto3 is blocking: upload in a thread so the worker's heartbeat keeps going.
        await asyncio.to_thread(
            self._client.put_object,
            Bucket=self.bucket,
            Key=key,
            Body=data,
            ContentType=content_type,
        )

    async def put_file(self, key: str, path: Path, content_type: str) -> None:
        await asyncio.to_thread(
            self._client.upload_file,
            str(path),
            self.bucket,
            key,
            ExtraArgs={"ContentType": content_type},
        )

    async def get(self, key: str, path: Path) -> None:
        await asyncio.to_thread(self._client.download_file, self.bucket, key, str(path))

    async def delete(self, key: str) -> None:
        await asyncio.to_thread(self._client.delete_object, Bucket=self.bucket, Key=key)

    def link(self, key: str) -> str:
        # Signed locally, no request: cheap enough to make for every clip on every page view.
        url: str = self._client.generate_presigned_url(
            "get_object", Params={"Bucket": self.bucket, "Key": key}, ExpiresIn=LINK_SECONDS
        )
        return url
