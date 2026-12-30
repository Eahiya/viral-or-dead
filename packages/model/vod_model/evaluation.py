"""How good the predictions are on reels that were not used to make them."""

from collections.abc import Callable, Sequence
from typing import Literal

import numpy as np
from pydantic import BaseModel

from vod_model.calibration import Fit, fit
from vod_model.curves import (
    Curve,
    Reel,
    biggest_drop,
    graph,
    observed_curve,
    real_average_watch,
    real_drop,
    steady_curve,
    steady_rate,
    weighted,
)

Method = Literal["calibrated", "heuristic", "average_curve", "duration_only"]
BASELINES: tuple[Method, ...] = ("average_curve", "duration_only")


class Score(BaseModel):
    method: Method
    mismatch: float
    """The typical gap between prediction and result, over everything entered, as a share."""
    retention_error: float | None
    """Mean absolute error of the curve, as a share. Only reels with a graph."""
    watch_error: float | None
    """Mean absolute error of the average watch time, in seconds."""
    drops_found: int
    """How often the biggest drop after the opening was found within 1 second."""


class Evaluation(BaseModel):
    """Every number comes from leaving one reel out, learning from the rest and predicting it."""

    reels: int
    with_graph: int
    with_watch: int
    with_drop: int
    scores: list[Score]

    def mismatch(self, method: Method) -> float:
        return next(s.mismatch for s in self.scores if s.method == method)

    @property
    def helps(self) -> bool:
        """Calibrating is worth it only if it beats the rules as written."""
        return self.mismatch("calibrated") < self.mismatch("heuristic")


def average_curve(training: Sequence[Curve], duration: float) -> Curve:
    """The mean of the real curves, matched by how far into the video a viewer is."""
    positions = np.linspace(0, 1, 201)
    shares = np.mean([c.at(positions * c.times[-1]) for c in training], axis=0)
    return Curve(positions * duration, shares)


def duration_only(training: Sequence[Curve], duration: float) -> Curve:
    """Knows nothing but the length: a straight line through share watched and log length."""
    lengths = np.log([c.times[-1] for c in training])
    watched = np.array([c.average_watch / c.times[-1] for c in training])
    slope = 0.0
    if np.ptp(lengths) > 0.1:
        slope = float(np.polyfit(lengths, watched, 1)[0])
    share = float(watched.mean() + slope * (np.log(duration) - lengths.mean()))
    return steady_curve(duration, steady_rate(duration, share))


def evaluate(reels: Sequence[Reel]) -> Evaluation:
    if len(reels) < 2:
        raise ValueError("Leaving one out needs at least 2 reels")
    fits = [Fit(r) for r in reels]
    observed = [observed_curve(r) for r in reels]
    curves: dict[Method, list[Curve]] = {
        "calibrated": [],
        "heuristic": [],
        "average_curve": [],
        "duration_only": [],
    }
    for i, reel in enumerate(reels):
        others = [f for j, f in enumerate(fits) if j != i]
        seen = [c for j, c in enumerate(observed) if j != i]
        curves["calibrated"].append(fits[i].curve(fit(others)))
        curves["heuristic"].append(fits[i].curve(np.ones(3)))
        curves["average_curve"].append(average_curve(seen, reel.duration))
        curves["duration_only"].append(duration_only(seen, reel.duration))

    drops = [real_drop(r) for r in reels]
    return Evaluation(
        reels=len(reels),
        with_graph=sum(r.insights.retention is not None for r in reels),
        with_watch=sum(real_average_watch(r) is not None for r in reels),
        with_drop=sum(d is not None for d in drops),
        scores=[score(method, made, reels, drops) for method, made in curves.items()],
    )


def mean_of(
    curves: Sequence[Curve], reels: Sequence[Reel], error: Callable[[Curve, Reel], float | None]
) -> float | None:
    found = [error(c, r) for c, r in zip(curves, reels, strict=True)]
    known = [e for e in found if e is not None]
    return round(sum(known) / len(known), 4) if known else None


def curve_error(curve: Curve, reel: Reel) -> float | None:
    """Compared only at the points that were entered."""
    given = graph(reel.insights)
    if given is None:
        return None
    return float(np.abs(curve.at(given.times[1:]) - given.shares[1:]).mean())


def watch_error(curve: Curve, reel: Reel) -> float | None:
    real = real_average_watch(reel)
    return None if real is None else abs(curve.average_watch - real)


def found_drop(curve: Curve, reel: Reel, real: int | None) -> bool:
    if real is None or reel.insights.retention is None:
        return False
    guess = biggest_drop(curve, reel.insights.retention[-1].time)
    return guess is not None and abs(guess - real) <= 1


def score(
    method: Method, curves: Sequence[Curve], reels: Sequence[Reel], drops: Sequence[int | None]
) -> Score:
    squares = [float((weighted(c, r) ** 2).sum()) for c, r in zip(curves, reels, strict=True)]
    return Score(
        method=method,
        mismatch=round(float(np.sqrt(np.mean(squares))), 4),
        retention_error=mean_of(curves, reels, curve_error),
        watch_error=mean_of(curves, reels, watch_error),
        drops_found=sum(found_drop(c, r, d) for c, r, d in zip(curves, reels, drops, strict=True)),
    )
