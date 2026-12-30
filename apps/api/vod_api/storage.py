"""Where videos live: a folder, or an S3-compatible bucket when one is configured."""

import shutil
import tempfile
from collections.abc import Iterator
from contextlib import AbstractContextManager, contextmanager
from functools import lru_cache
from pathlib import Path
from typing import TYPE_CHECKING, Any, Literal, Protocol

import boto3
from botocore.exceptions import ClientError
from fastapi import HTTPException, Response, status
from fastapi.responses import FileResponse, RedirectResponse

from vod_api.settings import get_settings

if TYPE_CHECKING:
    from mypy_boto3_s3 import S3Client

MEDIA_TYPE = "video/mp4"
# Long enough to watch a video, short enough that a copied address soon stops working.
LINK_SECONDS = 3600


class Storage(Protocol):
    def put(self, key: str, source: Path) -> None:
        """Move a local file into storage."""

    def local_copy(self, key: str) -> AbstractContextManager[Path]:
        """A readable local file, for as long as the context lasts."""

    def respond(self, key: str, disposition: str, cache: str) -> Response | None:
        """Send a stored video to the browser. None when it is missing."""

    def delete_folder(self, folder: str) -> None: ...


class LocalStorage:
    def __init__(self, root: Path) -> None:
        self.root = root.resolve()

    def _resolve(self, key: str) -> Path:
        path = (self.root / key).resolve()
        if path == self.root or not path.is_relative_to(self.root):
            raise ValueError("Storage key leaves the storage folder")
        return path

    def put(self, key: str, source: Path) -> None:
        target = self._resolve(key)
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(source, target)

    def local_path(self, key: str) -> Path:
        return self._resolve(key)

    @contextmanager
    def local_copy(self, key: str) -> Iterator[Path]:
        yield self._resolve(key)

    def respond(self, key: str, disposition: str, cache: str) -> Response | None:
        path = self._resolve(key)
        if not path.is_file():
            return None
        headers = {
            "Content-Disposition": disposition,
            "Cache-Control": cache,
            "X-Content-Type-Options": "nosniff",
        }
        return FileResponse(path, media_type=MEDIA_TYPE, headers=headers)

    def delete_folder(self, folder: str) -> None:
        path = self._resolve(folder)
        if path.exists():
            shutil.rmtree(path)


class S3Storage:
    def __init__(self, client: "S3Client", bucket: str) -> None:
        self.client = client
        self.bucket = bucket

    def put(self, key: str, source: Path) -> None:
        self.client.upload_file(
            str(source), self.bucket, key, ExtraArgs={"ContentType": MEDIA_TYPE}
        )
        source.unlink()

    @contextmanager
    def local_copy(self, key: str) -> Iterator[Path]:
        # Not kept afterwards: a copy left on another machine would survive deleting the video.
        with tempfile.TemporaryDirectory(prefix="vod-s3-") as folder:
            path = Path(folder) / "video.mp4"
            self.client.download_file(self.bucket, key, str(path))
            yield path

    def respond(self, key: str, disposition: str, cache: str) -> Response | None:
        try:
            self.client.head_object(Bucket=self.bucket, Key=key)
        except ClientError as error:
            if error.response["Error"]["Code"] in ("404", "NoSuchKey"):
                return None
            raise
        # The bucket stays private. The browser gets an address that expires.
        params: dict[str, Any] = {
            "Bucket": self.bucket,
            "Key": key,
            "ResponseContentDisposition": disposition,
            "ResponseContentType": MEDIA_TYPE,
            "ResponseCacheControl": cache,
        }
        url = self.client.generate_presigned_url("get_object", params, ExpiresIn=LINK_SECONDS)
        return RedirectResponse(url, headers={"Cache-Control": "no-store"})

    def delete_folder(self, folder: str) -> None:
        if not folder.strip("/."):
            raise ValueError("Refusing to delete the whole bucket")
        pages = self.client.get_paginator("list_objects_v2").paginate(
            Bucket=self.bucket, Prefix=f"{folder}/"
        )
        for page in pages:
            for item in page.get("Contents", []):
                self.client.delete_object(Bucket=self.bucket, Key=item["Key"])


@lru_cache
def get_storage() -> Storage:
    settings = get_settings()
    if settings.s3_bucket:
        client = boto3.client("s3", endpoint_url=settings.s3_endpoint_url or None)
        return S3Storage(client, settings.s3_bucket)
    return LocalStorage(settings.storage_dir)


def send_video(
    key: str,
    missing: str,
    *,
    disposition: str = "inline",
    cache: Literal["private", "private, no-cache"] = "private",
) -> Response:
    response = get_storage().respond(key, disposition, cache)
    if response is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, missing)
    return response
