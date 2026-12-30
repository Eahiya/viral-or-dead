from pydantic import BaseModel

from vod_analysis.timeline import second_lengths

HOOK_SECONDS = 3


class SecondFeatures(BaseModel):
    second: int
    length: float
    """1 except for a partial last second."""
    in_hook: bool
    cuts: int
    since_cut: float
    """Seconds since the last cut, or since the start, measured at the end of this second."""
    motion: float
    loudness_db: float | None
    """None means there is no audio track, which is different from silence."""


def build_rows(
    duration: float, cuts: list[float], motion: list[float], loudness: list[float] | None
) -> list[SecondFeatures]:
    rows = []
    for second, length in enumerate(second_lengths(duration)):
        end = second + length
        last_cut = max((c for c in cuts if c < end), default=0.0)
        rows.append(
            SecondFeatures(
                second=second,
                length=round(length, 3),
                in_hook=second < HOOK_SECONDS,
                cuts=sum(second <= c < second + 1 for c in cuts),
                since_cut=round(end - last_cut, 3),
                motion=motion[second],
                loudness_db=None if loudness is None else loudness[second],
            )
        )
    return rows
