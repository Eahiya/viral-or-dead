import math

HOOK_SECONDS = 3

# A sliver this short at the end of a video is rounding, not another second.
MIN_LAST_SECOND = 0.05


def second_count(duration: float) -> int:
    return max(1, math.ceil(duration - MIN_LAST_SECOND))


def second_lengths(duration: float) -> list[float]:
    """Every second lasts 1 except the last, which may be partial."""
    count = second_count(duration)
    return [1.0] * (count - 1) + [min(1.0, duration - (count - 1))]
