from pathlib import Path

import librosa
import numpy as np
from pydantic import BaseModel

from vod_analysis.ffmpeg import decode
from vod_analysis.probe import VideoInfo
from vod_analysis.progress import Progress, ignore
from vod_analysis.timeline import second_count

SAMPLE_RATE = 16_000
SILENCE_DB = -70.0
HOP = 512


class Audio(BaseModel):
    loudness: list[float]
    """RMS level of each second, in dBFS."""
    beat: list[float]
    """Strongest sudden onset in each second (librosa onset strength). 0 means nothing hits."""


def read_samples(path: Path) -> np.ndarray:
    # first_pts=0 keeps audio that starts late lined up with the picture.
    resample = f"aresample={SAMPLE_RATE}:async=1:first_pts=0"
    raw = decode(path, ["-map", "0:a:0", "-ac", "1", "-af", resample, "-f", "s16le"])
    return np.frombuffer(raw, np.int16).astype(np.float32) / 32768


def extract_audio(path: Path, info: VideoInfo, progress: Progress = ignore) -> Audio | None:
    """None when there is no audio track."""
    if not info.has_audio:
        return None
    count = second_count(info.duration)
    samples = librosa.util.fix_length(read_samples(path), size=count * SAMPLE_RATE)
    onsets = librosa.onset.onset_strength(y=samples, sr=SAMPLE_RATE, hop_length=HOP)
    onset_seconds = np.arange(len(onsets)) * HOP // SAMPLE_RATE
    loudness, beat = [], []
    for second in range(count):
        chunk = samples[second * SAMPLE_RATE : (second + 1) * SAMPLE_RATE].astype(np.float64)
        rms = float(np.sqrt(np.mean(chunk**2)))
        loudness.append(round(max(SILENCE_DB, 20 * np.log10(rms)), 1) if rms > 0 else SILENCE_DB)
        beat.append(round(float(onsets[onset_seconds == second].max()), 2))
    return Audio(loudness=loudness, beat=beat)
