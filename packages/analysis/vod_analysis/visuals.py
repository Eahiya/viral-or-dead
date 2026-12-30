from pathlib import Path

import numpy as np
from pydantic import BaseModel
from scenedetect import ContentDetector, detect

from vod_analysis.ffmpeg import decode
from vod_analysis.probe import VideoInfo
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


def extract_visuals(path: Path, info: VideoInfo) -> Visuals:
    scenes = detect(str(path), ContentDetector(min_scene_len=MIN_SCENE_SECONDS))
    cuts = [round(start.seconds, 3) for start, _ in scenes[1:]]
    return Visuals(cuts=cuts, motion=measure_motion(path, info.duration, cuts))


def measure_motion(path: Path, duration: float, cuts: list[float]) -> list[float]:
    scaling = f"fps={SAMPLE_FPS},scale={SAMPLE_WIDTH}:{SAMPLE_HEIGHT},format=gray"
    raw = decode(path, ["-map", "0:v:0", "-vf", scaling, "-f", "rawvideo"])
    frames = np.frombuffer(raw, np.uint8).reshape(-1, SAMPLE_HEIGHT, SAMPLE_WIDTH)
    if len(frames) < 2:
        raise ValueError("The video has too few readable frames")

    change = np.abs(np.diff(frames.astype(np.int16), axis=0)).mean(axis=(1, 2)) / 255
    times = np.arange(1, len(frames)) / SAMPLE_FPS
    # A cut changes every pixel but is not movement, so leave those frames out.
    step = 1 / SAMPLE_FPS
    usable = np.ones(len(times), dtype=bool)
    for cut in cuts:
        usable &= ~((times - 1.5 * step <= cut) & (cut <= times + 0.5 * step))

    motion: list[float] = []
    for second in range(second_count(duration)):
        inside = (times >= second) & (times < second + 1)
        chosen = inside & usable if (inside & usable).any() else inside
        # With no frame to compare, repeat the last known value rather than claim stillness.
        fallback = motion[-1] if motion else 0.0
        motion.append(round(float(change[chosen].mean()), 5) if chosen.any() else fallback)
    return motion
