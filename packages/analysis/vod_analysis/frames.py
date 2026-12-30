"""Colour frames for text and face detection, sampled more densely in the hook."""

import subprocess
from collections.abc import Iterator
from pathlib import Path

import numpy as np
from numpy.typing import NDArray

from vod_analysis.ffmpeg import input_args
from vod_analysis.probe import VideoInfo
from vod_analysis.timeline import HOOK_SECONDS, MIN_LAST_SECOND, second_count

Frame = NDArray[np.uint8]

GRID_FPS = 2
LONG_SIDE = 640


def sample_times(duration: float) -> list[float]:
    """Every half second in the hook, then once in the middle of each second."""
    end = duration - MIN_LAST_SECOND
    times: list[float] = []
    for second in range(second_count(duration)):
        middle = second + 0.5
        if second < HOOK_SECONDS or middle > end:
            times.append(float(second))
        if middle <= end:
            times.append(middle)
    return times


def frame_size(info: VideoInfo) -> tuple[int, int]:
    scale = min(1.0, LONG_SIDE / max(info.width, info.height))
    return max(2, round(info.width * scale / 2) * 2), max(2, round(info.height * scale / 2) * 2)


def sample_frames(path: Path, info: VideoInfo) -> Iterator[tuple[float, Frame]]:
    width, height = frame_size(info)
    wanted = {round(t * GRID_FPS): t for t in sample_times(info.duration)}
    # round=up means frame k shows the picture at exactly k / fps, never a later one.
    chain = f"fps={GRID_FPS}:round=up,scale={width}:{height},format=bgr24"
    process = subprocess.Popen(  # noqa: S603  argument list, no shell
        [
            *("ffmpeg", "-v", "error", "-nostdin", *input_args(path)),
            *("-map", "0:v:0", "-vf", chain, "-frames:v", str(max(wanted) + 1)),
            *("-f", "rawvideo", "pipe:1"),
        ],
        stdout=subprocess.PIPE,
    )
    assert process.stdout is not None  # noqa: S101  always set with stdout=PIPE
    try:
        size = width * height * 3
        index = 0
        while len(raw := process.stdout.read(size)) == size:
            if index in wanted:
                yield wanted[index], np.frombuffer(raw, np.uint8).reshape(height, width, 3)
            index += 1
        if process.wait(timeout=30) != 0 or index == 0:
            raise ValueError("The video could not be decoded")
    finally:
        process.kill()
        process.stdout.close()
        process.wait()


def jpeg_at(path: Path, info: VideoInfo, time: float) -> bytes:
    """The picture at one moment, for the agent to look at."""
    width, height = frame_size(info)
    seek = ["-ss", f"{min(time, max(0.0, info.duration - 0.2)):.3f}"]
    # -ss before the input seeks quickly, so it goes in front of the arguments for the file.
    result = subprocess.run(  # noqa: S603  argument list, no shell
        [
            *("ffmpeg", "-v", "error", "-nostdin", *seek, *input_args(path)),
            *("-map", "0:v:0", "-frames:v", "1", "-vf", f"scale={width}:{height}"),
            *("-q:v", "4", "-c:v", "mjpeg", "-f", "image2pipe", "pipe:1"),
        ],
        capture_output=True,
        check=True,
        timeout=30,
    )
    return result.stdout
