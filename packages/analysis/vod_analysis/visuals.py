from pathlib import Path

import numpy as np
from numpy.typing import NDArray
from pydantic import BaseModel
from scenedetect import ContentDetector, detect

from vod_analysis.ffmpeg import decode
from vod_analysis.probe import VideoInfo
from vod_analysis.progress import Progress, ignore
from vod_analysis.timeline import second_count

# Motion is measured on small grey frames: enough to see movement, cheap on a laptop.
SAMPLE_FPS = 10
SAMPLE_WIDTH, SAMPLE_HEIGHT = 90, 160
MIN_SCENE_SECONDS = 0.3


class Visuals(BaseModel):
    cuts: list[float]
    """Times of scene cuts, in seconds."""
    motion: list[float]
    """Average change between frames 0.1 s apart, per second. 0 is frozen, 1 is black to white."""
    brightness: list[float]
    contrast: list[float]
    loop_similarity: float
    """How much the last frame looks like the first, from 0 to 1."""


def extract_visuals(path: Path, info: VideoInfo, progress: Progress = ignore) -> Visuals:
    scenes = detect(str(path), ContentDetector(min_scene_len=MIN_SCENE_SECONDS))
    cuts = [round(start.seconds, 3) for start, _ in scenes[1:]]
    frames = grey_frames(path)
    count = second_count(info.duration)
    seconds = np.arange(len(frames)) // SAMPLE_FPS
    by_second = [frames[seconds == min(s, seconds[-1])] / 255 for s in range(count)]
    return Visuals(
        cuts=cuts,
        motion=measure_motion(frames, count, cuts),
        brightness=[round(float(f.mean()), 4) for f in by_second],
        contrast=[round(float(f.std(axis=(1, 2)).mean()), 4) for f in by_second],
        loop_similarity=round(similarity(frames[0], frames[-1]), 4),
    )


def grey_frames(path: Path) -> NDArray[np.uint8]:
    scaling = f"fps={SAMPLE_FPS}:round=up,scale={SAMPLE_WIDTH}:{SAMPLE_HEIGHT},format=gray"
    raw = decode(path, ["-map", "0:v:0", "-vf", scaling, "-f", "rawvideo"])
    frames = np.frombuffer(raw, np.uint8).reshape(-1, SAMPLE_HEIGHT, SAMPLE_WIDTH)
    if len(frames) < 2:
        raise ValueError("The video has too few readable frames")
    return frames


def similarity(first: NDArray[np.uint8], last: NDArray[np.uint8]) -> float:
    """1 when two frames show the same picture, 0 when they are unrelated."""
    a, b = first.astype(float), last.astype(float)
    if a.std() < 1 or b.std() < 1:  # A plain colour has no pattern to correlate.
        return 1 - float(np.abs(a - b).mean()) / 255
    return max(0.0, float(np.corrcoef(a.ravel(), b.ravel())[0, 1]))


def measure_motion(frames: NDArray[np.uint8], count: int, cuts: list[float]) -> list[float]:
    change = np.abs(np.diff(frames.astype(np.int16), axis=0)).mean(axis=(1, 2)) / 255
    times = np.arange(1, len(frames)) / SAMPLE_FPS
    # A cut changes every pixel but is not movement, so leave those frames out.
    step = 1 / SAMPLE_FPS
    usable = np.ones(len(times), dtype=bool)
    for cut in cuts:
        usable &= ~((times - 1.5 * step <= cut) & (cut <= times + 0.5 * step))

    motion: list[float] = []
    for second in range(count):
        inside = (times >= second) & (times < second + 1)
        chosen = inside & usable if (inside & usable).any() else inside
        # With no frame to compare, repeat the last known value rather than claim stillness.
        fallback = motion[-1] if motion else 0.0
        motion.append(round(float(change[chosen].mean()), 5) if chosen.any() else fallback)
    return motion
