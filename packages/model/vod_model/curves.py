"""Retention curves as arrays, and how far a predicted one is from real results."""

from dataclasses import dataclass
from math import ceil, exp, floor, log

import numpy as np
from numpy.typing import NDArray
from scipy.optimize import brentq

from vod_analysis import Features
from vod_model.insights import Insights
from vod_model.schema import Prediction

Array = NDArray[np.float64]

# Every video loses most viewers in the opening. Finding that drop would prove nothing.
OPENING_SECONDS = 3
SMALLEST_SHARE = 0.01


@dataclass(frozen=True)
class Reel:
    """One posted video: what was measured in it, and what really happened."""

    features: Features
    insights: Insights

    @property
    def duration(self) -> float:
        return self.features.duration


@dataclass(frozen=True)
class Curve:
    times: Array
    shares: Array

    def at(self, times: Array | float) -> Array:
        return np.asarray(np.interp(times, self.times, self.shares))

    @property
    def average_watch(self) -> float:
        return float(np.trapezoid(self.shares, self.times))


def predicted_curve(prediction: Prediction) -> Curve:
    return Curve(
        np.array([p.time for p in prediction.points]),
        np.array([p.retention for p in prediction.points]),
    )


def steady_curve(duration: float, rate: float) -> Curve:
    """Viewers leave at the same pace from start to end."""
    times = np.append(np.arange(0, ceil(duration)), duration).astype(np.float64)
    return Curve(times, np.exp(-rate * times))


def steady_rate(duration: float, watched: float) -> float:
    """The pace at which an average viewer watches this share of the video."""
    watched = min(1 - SMALLEST_SHARE, max(SMALLEST_SHARE, watched))

    def gap(total: float) -> float:
        return (1 - exp(-total)) / total - watched

    return float(brentq(gap, 1e-6, 1e3)) / duration


def pace(share: float, time: float) -> float:
    return -log(max(SMALLEST_SHARE, share)) / time


def graph(insights: Insights) -> Curve | None:
    """The points as entered. Everyone is there at the start."""
    if insights.retention is None:
        return None
    points = [p for p in insights.retention if p.time > 0]
    return Curve(
        np.array([0.0, *(p.time for p in points)]), np.array([1.0, *(p.share for p in points)])
    )


def observed_curve(reel: Reel) -> Curve:
    """The best guess at the whole real curve. The baselines learn from it."""
    given, insights, duration = graph(reel.insights), reel.insights, reel.duration
    if given is not None:
        last = float(given.times[-1])
        if last >= duration:
            return given
        end = float(given.shares[-1]) * exp(
            -pace(float(given.shares[-1]), last) * (duration - last)
        )
        return Curve(np.append(given.times, duration), np.append(given.shares, end))
    if insights.average_watch is not None:
        return steady_curve(duration, steady_rate(duration, insights.average_watch / duration))
    assert insights.skip_rate is not None  # noqa: S101  (Insights holds at least one result.)
    return steady_curve(duration, pace(1 - insights.skip_rate, insights.skip_second))


def real_average_watch(reel: Reel) -> float | None:
    """As entered, or the area under a complete graph. Replays count as one full watch."""
    if reel.insights.average_watch is not None:
        return min(reel.insights.average_watch, reel.duration)
    given = graph(reel.insights)
    if given is not None and largest_gap(given) <= 5 and given.times[-1] >= reel.duration - 1:
        return min(given.average_watch, reel.duration)
    return None


def largest_gap(curve: Curve) -> float:
    return float(np.diff(curve.times).max())


def mismatches(curve: Curve, reel: Reel) -> list[Array]:
    """Predicted minus real, as shares, with one array for each kind of result entered."""
    found: list[Array] = []
    insights = reel.insights
    if (given := graph(insights)) is not None:
        found.append(curve.at(given.times[1:]) - given.shares[1:])
    if insights.average_watch is not None:
        real = min(insights.average_watch, reel.duration)
        found.append(np.array([(curve.average_watch - real) / reel.duration]))
    if insights.skip_rate is not None:
        found.append(np.array([float(curve.at(insights.skip_second)) - (1 - insights.skip_rate)]))
    return found


def weighted(curve: Curve, reel: Reel) -> Array:
    """The same, scaled so that the squares add up to an average. Every reel counts the same."""
    parts = mismatches(curve, reel)
    return np.concatenate([part / np.sqrt(part.size * len(parts)) for part in parts])


def biggest_drop(curve: Curve, end: float) -> int | None:
    """The second after the opening in which most viewers leave, up to `end`."""
    seconds = np.arange(OPENING_SECONDS, floor(end) + 1)
    if seconds.size < 3:
        return None
    lost = -np.diff(curve.at(seconds.astype(np.float64)))
    return int(seconds[lost.argmax()]) if lost.max() > 0 else None


def real_drop(reel: Reel) -> int | None:
    """None when the graph is missing or too coarse to say in which second viewers left."""
    given = graph(reel.insights)
    if given is None or largest_gap(given) > 1:
        return None
    return biggest_drop(given, float(given.times[-1]))
