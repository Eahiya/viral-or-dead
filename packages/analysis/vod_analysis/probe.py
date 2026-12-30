"""Decide from the content of a file whether we can analyse it."""

import json
import subprocess
from pathlib import Path

from pydantic import BaseModel, computed_field

from vod_analysis.ffmpeg import input_args

MIN_SECONDS = 3
MAX_SECONDS = 90
# Containers round durations, so a 90 s export is often 90.02 s.
TOLERANCE_SECONDS = 0.1
MAX_SIDE = 4096


class InvalidVideo(Exception):
    """The message is written for the person who uploaded the file."""


class VideoInfo(BaseModel):
    duration: float
    width: int
    height: int
    has_audio: bool

    @computed_field  # type: ignore[prop-decorator]
    @property
    def is_vertical(self) -> bool:
        return self.height > self.width


def probe(path: Path) -> VideoInfo:
    command = ["ffprobe", "-v", "error", "-of", "json", "-show_streams", "-show_format"]
    try:
        result = subprocess.run(  # noqa: S603  argument list, no shell
            [*command, *input_args(path)], capture_output=True, check=True, timeout=30
        )
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired) as error:
        raise InvalidVideo("This file is not a readable MP4 or MOV video.") from error

    data = json.loads(result.stdout)
    streams = data.get("streams", [])
    video = next(
        (
            s
            for s in streams
            if s.get("codec_type") == "video" and not s.get("disposition", {}).get("attached_pic")
        ),
        None,
    )
    if video is None or not video.get("width") or not video.get("height"):
        raise InvalidVideo("This file has no video in it. Upload an MP4 or MOV video.")

    duration = float(video.get("duration") or data.get("format", {}).get("duration") or 0)
    if not MIN_SECONDS - TOLERANCE_SECONDS <= duration <= MAX_SECONDS + TOLERANCE_SECONDS:
        raise InvalidVideo(
            f"This video is {duration:.1f} seconds long. Upload one of 3 to 90 seconds."
        )

    width, height = int(video["width"]), int(video["height"])
    if max(width, height) > MAX_SIDE:
        raise InvalidVideo("This video is larger than 4K. Export it at a smaller size.")
    rotation = next((d["rotation"] for d in video.get("side_data_list", []) if "rotation" in d), 0)
    if round(float(rotation)) % 180:
        width, height = height, width

    return VideoInfo(
        duration=duration,
        width=width,
        height=height,
        has_audio=any(s.get("codec_type") == "audio" for s in streams),
    )


def frame_rate(path: Path) -> float:
    """Frames per second, at most 60. Phones vary the rate, so this is the average."""
    result = subprocess.run(  # noqa: S603  argument list, no shell
        [
            *("ffprobe", "-v", "error", "-of", "csv=p=0", "-select_streams", "v:0"),
            *("-show_entries", "stream=avg_frame_rate", *input_args(path)),
        ],
        capture_output=True,
        check=True,
        timeout=30,
        text=True,
    )
    top, _, bottom = result.stdout.strip().strip(",").partition("/")
    rate = float(top) / float(bottom or 1) if float(bottom or 1) else 0
    return min(60.0, round(rate, 3)) if rate >= 1 else 30.0
