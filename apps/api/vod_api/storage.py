"""Where videos live. Production will add an S3-compatible class with the same methods."""

import shutil
from functools import lru_cache
from pathlib import Path
from typing import Protocol

from vod_api.settings import get_settings


class Storage(Protocol):
    def put(self, key: str, source: Path) -> None:
        """Move a local file into storage."""

    def local_path(self, key: str) -> Path:
        """A readable local copy of a stored file."""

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

    def delete_folder(self, folder: str) -> None:
        path = self._resolve(folder)
        if path.exists():
            shutil.rmtree(path)


@lru_cache
def get_storage() -> Storage:
    return LocalStorage(get_settings().storage_dir)
