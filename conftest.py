"""Small videos made with FFmpeg, so no real footage is needed in the repository."""

import shutil
import subprocess
from pathlib import Path

import cv2
import numpy as np
import pytest
from sqlalchemy import Engine, create_engine
from sqlalchemy.pool import StaticPool

from vod_api import db
from vod_api import storage as storage_module
from vod_api.models import Base
from vod_api.storage import LocalStorage

SIZE = "180x320"


def render(path: Path, *args: str) -> Path:
    command = ["ffmpeg", "-v", "error", "-y", *args, "-pix_fmt", "yuv420p", str(path)]
    subprocess.run(command, check=True, timeout=60)  # noqa: S603
    return path


@pytest.fixture(scope="session")
def videos(tmp_path_factory: pytest.TempPathFactory) -> Path:
    return tmp_path_factory.mktemp("videos")


@pytest.fixture(scope="session")
def still_then_busy(videos: Path) -> Path:
    """6 s. Still red and silent for 3 s, then a cut at 0:03 to moving noise with a loud tone."""
    return render(
        videos / "still_then_busy.mp4",
        *("-f", "lavfi", "-i", f"color=c=red:s={SIZE}:r=30:d=3"),
        *("-f", "lavfi", "-i", f"testsrc2=s={SIZE}:r=30:d=3"),
        *("-f", "lavfi", "-i", "anullsrc=r=44100:cl=mono:d=3"),
        *("-f", "lavfi", "-i", "sine=frequency=440:sample_rate=44100:duration=3"),
        *("-filter_complex", "[0][2][1][3]concat=n=2:v=1:a=1"),
    )


@pytest.fixture(scope="session")
def no_audio(videos: Path) -> Path:
    """4.5 s, landscape, no audio track."""
    return render(videos / "silent.mp4", "-f", "lavfi", "-i", "testsrc2=s=320x180:r=30:d=4.5")


@pytest.fixture(scope="session")
def short_audio(videos: Path) -> Path:
    """The audio track ends 2 s before the 5 s video does."""
    return render(
        videos / "short_audio.mov",
        *("-f", "lavfi", "-i", f"testsrc2=s={SIZE}:r=30:d=5"),
        *("-f", "lavfi", "-i", "sine=duration=3"),
    )


@pytest.fixture(scope="session")
def slow_and_large(videos: Path) -> Path:
    """25 frames per second and larger than Instagram shows."""
    return render(videos / "large.mp4", "-f", "lavfi", "-i", "testsrc2=s=1440x2560:r=25:d=4")


@pytest.fixture(scope="session")
def rotated(videos: Path, no_audio: Path) -> Path:
    """Landscape pixels with a rotation flag, the way phones store vertical video."""
    path = videos / "rotated.mp4"
    command = ["ffmpeg", "-v", "error", "-y", "-display_rotation", "90", "-i", str(no_audio)]
    subprocess.run([*command, "-c", "copy", str(path)], check=True, timeout=60)  # noqa: S603
    return path


@pytest.fixture(scope="session")
def too_short(videos: Path) -> Path:
    return render(videos / "short.mp4", "-f", "lavfi", "-i", f"testsrc2=s={SIZE}:r=30:d=1")


@pytest.fixture(scope="session")
def too_long(videos: Path) -> Path:
    return render(videos / "long.mp4", "-f", "lavfi", "-i", "color=s=64x64:r=5:d=95")


@pytest.fixture(scope="session")
def webm(videos: Path) -> Path:
    """A real video in a container we do not accept, with a misleading extension."""
    path = videos / "webm_really.mp4"
    source = ["-f", "lavfi", "-i", f"testsrc2=s={SIZE}:r=10:d=4", "-c:v", "libvpx"]
    return render(path, *source, "-f", "webm")


ASSETS = Path(__file__).parent / "packages/analysis/tests/assets"


@pytest.fixture(scope="session")
def text_and_face(videos: Path) -> Path:
    """8 s, no audio. Plain for 2 s, then on-screen text for 3 s, then a face for 3 s."""
    plain = np.full((640, 360, 3), (60, 40, 30), np.uint8)
    text = plain.copy()
    cv2.putText(text, "STOP SCROLLING", (30, 300), cv2.FONT_HERSHEY_DUPLEX, 1.1, (255,) * 3, 3)
    face = plain.copy()
    portrait = cv2.imread(str(ASSETS / "face.jpg"))
    assert portrait is not None  # noqa: S101
    face[200:456, 52:308] = portrait
    inputs: list[str] = []
    for name, image, seconds in (("plain", plain, 2), ("text", text, 3), ("face", face, 3)):
        still = videos / f"{name}.png"
        cv2.imwrite(str(still), image)
        inputs += ["-loop", "1", "-framerate", "30", "-t", str(seconds), "-i", str(still)]
    concat = ["-filter_complex", "[0][1][2]concat=n=3:v=1"]
    return render(videos / "text_and_face.mp4", *inputs, *concat)


@pytest.fixture(scope="session")
def spoken(videos: Path) -> Path:
    """7 s with a computer voice that starts at 0:02. Needs FFmpeg built with flite."""
    filters = subprocess.run(  # noqa: S603
        [shutil.which("ffmpeg") or "ffmpeg", "-hide_banner", "-filters"],
        capture_output=True,
        text=True,
        check=True,
    )
    if " flite " not in filters.stdout:
        pytest.skip("This FFmpeg build has no speech synthesiser")
    words = "Discipline beats motivation. Start before you are ready."
    return render(
        videos / "spoken.mp4",
        *("-f", "lavfi", "-i", f"color=c=navy:s={SIZE}:r=30:d=7"),
        *("-f", "lavfi", "-i", f"flite=text='{words}':voice=slt"),
        *("-af", "adelay=2000,apad", "-t", "7"),
    )


@pytest.fixture
def database(monkeypatch: pytest.MonkeyPatch) -> Engine:
    """An empty in-memory database. Compose runs the same models on PostgreSQL."""
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    Base.metadata.create_all(engine)
    monkeypatch.setattr(db, "get_engine", lambda: engine)
    return engine


@pytest.fixture
def storage(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> LocalStorage:
    local = LocalStorage(tmp_path / "storage")
    monkeypatch.setattr(storage_module, "get_storage", lambda: local)
    return local
