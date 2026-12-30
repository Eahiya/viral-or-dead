from collections.abc import Iterator
from pathlib import Path

import boto3
import pytest
from moto import mock_aws

from vod_api.storage import LocalStorage, S3Storage


@pytest.mark.parametrize("key", ["../outside", "/etc/passwd", "a/../../outside", ".", ""])
def test_keys_cannot_leave_the_folder(tmp_path: Path, key: str) -> None:
    storage = LocalStorage(tmp_path / "root")
    with pytest.raises(ValueError):
        storage.local_path(key)
    with pytest.raises(ValueError):
        storage.delete_folder(key)


@pytest.fixture
def bucket(monkeypatch: pytest.MonkeyPatch) -> Iterator[S3Storage]:
    for name in ("AWS_ACCESS_KEY_ID", "AWS_SECRET_ACCESS_KEY"):
        monkeypatch.setenv(name, "test")
    with mock_aws():
        client = boto3.client("s3", region_name="us-east-1")
        client.create_bucket(Bucket="videos")
        yield S3Storage(client, "videos")


def test_a_bucket_keeps_videos_and_leaves_no_copies(bucket: S3Storage, tmp_path: Path) -> None:
    source = tmp_path / "upload"
    source.write_bytes(b"video")
    bucket.put("one/source.mp4", source)
    assert not source.exists()
    with bucket.local_copy("one/source.mp4") as path:
        assert path.read_bytes() == b"video"
    assert not path.exists()


def test_a_bucket_sends_the_browser_an_address_that_expires(
    bucket: S3Storage, tmp_path: Path
) -> None:
    source = tmp_path / "upload"
    source.write_bytes(b"video")
    bucket.put("one/source.mp4", source)
    response = bucket.respond("one/source.mp4", "inline", "private")
    assert response is not None
    assert response.status_code == 307
    assert "Expires" in response.headers["location"]
    assert bucket.respond("one/cut.mp4", "inline", "private") is None


def test_deleting_from_a_bucket_removes_one_folder_only(bucket: S3Storage, tmp_path: Path) -> None:
    for key in ("one/source.mp4", "one/cut.mp4", "one-more/source.mp4"):
        source = tmp_path / "upload"
        source.write_bytes(b"video")
        bucket.put(key, source)
    bucket.delete_folder("one")
    left = bucket.client.list_objects_v2(Bucket="videos")["Contents"]
    assert [item["Key"] for item in left] == ["one-more/source.mp4"]
    with pytest.raises(ValueError):
        bucket.delete_folder("")
