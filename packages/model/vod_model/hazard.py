"""Discrete-time hazard maths.

The hazard of a second is the chance that someone still watching leaves during it. Retention is the
running product of (1 - hazard), so it can never rise.
"""

from collections.abc import Sequence


def retention_curve(hazards: Sequence[float], lengths: Sequence[float]) -> list[float]:
    """Retention at the start, then at the end of each second. Starts at 1."""
    curve = [1.0]
    for hazard, length in zip(hazards, lengths, strict=True):
        if not 0 <= hazard <= 1:
            raise ValueError("A hazard must be between 0 and 1")
        curve.append(curve[-1] * (1 - hazard) ** length)
    return curve


def average_watch_time(curve: Sequence[float], lengths: Sequence[float]) -> float:
    """Area under the retention curve, in seconds."""
    pairs = zip(curve[:-1], curve[1:], lengths, strict=True)
    return sum((start + end) / 2 * length for start, end, length in pairs)
