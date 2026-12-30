from pydantic import BaseModel

from vod_analysis.audio import Audio
from vod_analysis.faces import Faces
from vod_analysis.probe import VideoInfo
from vod_analysis.speech import Speech, Word
from vod_analysis.text import ScreenText
from vod_analysis.timeline import HOOK_SECONDS, second_lengths
from vod_analysis.visuals import Visuals


class SecondFeatures(BaseModel):
    """What was measured in one second. Sound and speech are None without an audio track, which is
    different from silence."""

    second: int
    length: float
    """1 except for a partial last second."""
    position: float
    """Where this second starts, as a share of the whole video."""
    in_hook: bool

    cuts: int
    since_cut: float
    """Seconds since the last cut, or since the start, measured at the end of this second."""
    motion: float
    brightness: float
    contrast: float
    face_present: bool
    face_size: float

    text_present: bool
    text_characters: int
    text_area: float

    words: int | None
    speech_share: float | None
    """Share of the second filled with speech. Silence is the rest."""

    loudness_db: float | None
    loudness_change_db: float | None
    beat: float | None


class Features(BaseModel):
    duration: float
    first_word_at: float | None
    first_text_at: float | None
    loop_similarity: float
    seconds: list[SecondFeatures]


def speech_share(words: list[Word], start: float, length: float) -> float:
    overlap = sum(max(0.0, min(w.end, start + length) - max(w.start, start)) for w in words)
    return min(1.0, overlap / length)


def build_features(
    info: VideoInfo,
    visuals: Visuals,
    audio: Audio | None,
    speech: Speech | None,
    text: ScreenText,
    faces: Faces,
) -> Features:
    seconds = []
    for second, length in enumerate(second_lengths(info.duration)):
        end = second + length
        last_cut = max((c for c in visuals.cuts if c < end), default=0.0)
        lines = [s.lines for s in text.samples if second <= s.time < second + 1]
        face_sizes = [s.largest for s in faces.samples if second <= s.time < second + 1]
        characters = max((sum(len(line.text) for line in sample) for sample in lines), default=0)
        previous = max(0, second - 1)
        seconds.append(
            SecondFeatures(
                second=second,
                length=round(length, 3),
                position=round(second / info.duration, 4),
                in_hook=second < HOOK_SECONDS,
                cuts=sum(second <= c < second + 1 for c in visuals.cuts),
                since_cut=round(end - last_cut, 3),
                motion=visuals.motion[second],
                brightness=visuals.brightness[second],
                contrast=visuals.contrast[second],
                face_present=any(size > 0 for size in face_sizes),
                face_size=max(face_sizes, default=0.0),
                text_present=characters > 0,
                text_characters=characters,
                text_area=round(
                    max((min(1.0, sum(line.area for line in s)) for s in lines), default=0.0), 4
                ),
                words=None
                if speech is None
                else sum(second <= (w.start + w.end) / 2 < second + 1 for w in speech.words),
                speech_share=None
                if speech is None
                else round(speech_share(speech.words, second, length), 3),
                loudness_db=None if audio is None else audio.loudness[second],
                loudness_change_db=None
                if audio is None
                else round(audio.loudness[second] - audio.loudness[previous], 1),
                beat=None if audio is None else audio.beat[second],
            )
        )
    return Features(
        duration=info.duration,
        first_word_at=speech.words[0].start if speech and speech.words else None,
        first_text_at=next((s.time for s in text.samples if s.lines), None),
        loop_similarity=visuals.loop_similarity,
        seconds=seconds,
    )
