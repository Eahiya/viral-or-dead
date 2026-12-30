from pathlib import Path

import pytest

from vod_api.storage import LocalStorage


@pytest.mark.parametrize("key", ["../outside", "/etc/passwd", "a/../../outside", ".", ""])
def test_keys_cannot_leave_the_folder(tmp_path: Path, key: str) -> None:
    storage = LocalStorage(tmp_path / "root")
    with pytest.raises(ValueError):
        storage.local_path(key)
    with pytest.raises(ValueError):
        storage.delete_folder(key)
