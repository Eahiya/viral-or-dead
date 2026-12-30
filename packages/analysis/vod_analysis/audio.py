from pathlib import Path

import numpy as np

from vod_analysis.ffmpeg import decode
from vod_analysis.probe import VideoInfo
from vod_analysis.timeline import second_count

SAMPLE_RATE = 16_000
SILENCE_DB = -70.0


def extract_audio(path: Path, info: VideoInfo) -> list[float] | None:
    """Loudness (RMS, dBFS) for each second, or None when there is no audio track."""
    if not info.has_audio:
        return None
    # first_pts=0 keeps audio that starts late lined up with the picture.
    raw = decode(
        path,
        [
            *("-map", "0:a:0", "-ac", "1", "-af", f"aresample={SAMPLE_RATE}:async=1:first_pts=0"),
            *("-f", "s16le"),
        ],
    )
    samples = np.frombuffer(raw, np.int16).astype(np.float64) / 32768
    loudness = []
    for second in range(second_count(info.duration)):
        chunk = samples[second * SAMPLE_RATE : (second + 1) * SAMPLE_RATE]
        rms = float(np.sqrt(np.mean(chunk**2))) if len(chunk) else 0.0
        loudness.append(round(max(SILENCE_DB, 20 * np.log10(rms)), 1) if rms > 0 else SILENCE_DB)
    return loudness
