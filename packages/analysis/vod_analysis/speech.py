import os
from functools import lru_cache
from pathlib import Path

from faster_whisper import WhisperModel
from pydantic import BaseModel

from vod_analysis.audio import read_samples
from vod_analysis.probe import VideoInfo
from vod_analysis.progress import Progress, ignore

# A model name to download, or a folder that already holds one. The Docker image has it built in.
MODEL = os.environ.get("WHISPER_MODEL", "base")


class Word(BaseModel):
    start: float
    end: float
    text: str


class Speech(BaseModel):
    language: str | None
    words: list[Word]


@lru_cache
def load_model() -> WhisperModel:
    return WhisperModel(MODEL, device="cpu", compute_type="int8")


def extract_speech(path: Path, info: VideoInfo, progress: Progress = ignore) -> Speech | None:
    """None when there is no audio track. A track with music only gives no words."""
    if not info.has_audio:
        return None
    # The voice filter skips music and silence, where Whisper otherwise invents words.
    segments, details = load_model().transcribe(
        read_samples(path),
        vad_filter=True,
        word_timestamps=True,
        condition_on_previous_text=False,
        # Whisper retries repeated phrases, such as a chant, up to five times. One retry gives the
        # same words in a third of the time.
        temperature=[0.0, 0.4],
    )
    words = []
    for segment in segments:
        for word in segment.words or []:
            text = word.word.strip()
            start = min(float(word.start), info.duration)
            end = min(float(word.end), info.duration)
            if text and end > start:
                words.append(Word(start=round(start, 2), end=round(end, 2), text=text))
        progress(min(1.0, segment.end / info.duration))
    return Speech(language=details.language if words else None, words=words)
