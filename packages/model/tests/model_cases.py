"""Videos described second by second, without any file."""

from vod_analysis import Features, SecondFeatures

LIVELY, STILL = 0.1, 0.0
FAST_CUTS = [float(s) for s in range(1, 10)]


def build(
    seconds: int,
    cuts: list[float],
    motion: list[float],
    loudness: list[float] | None,
    speech: list[float] | None = None,
    text: list[bool] | None = None,
) -> Features:
    """A video where someone talks the whole time unless told otherwise."""
    if speech is None and loudness is not None:
        speech = [1.0] * seconds
    text = text or [False] * seconds
    rows = [
        SecondFeatures(
            second=s,
            length=1,
            position=s / seconds,
            in_hook=s < 3,
            cuts=0,
            since_cut=s + 1 - max((c for c in cuts if c < s + 1), default=0),
            motion=motion[s],
            brightness=0.5,
            contrast=0.2,
            face_present=False,
            face_size=0,
            text_present=text[s],
            text_characters=10 * text[s],
            text_area=0.1 * text[s],
            words=None if speech is None else round(3 * speech[s]),
            speech_share=None if speech is None else speech[s],
            loudness_db=None if loudness is None else loudness[s],
            loudness_change_db=None if loudness is None else 0,
            beat=None if loudness is None else 0,
        )
        for s in range(seconds)
    ]
    return Features(
        duration=seconds,
        first_word_at=next((float(s) for s in range(seconds) if speech and speech[s]), None),
        first_text_at=next((float(s) for s in range(seconds) if text[s]), None),
        loop_similarity=0,
        seconds=rows,
    )


def steady(seconds: int) -> list[float]:
    return [-20.0] * seconds
