"""Stage B: scale the rules to match real reels.

Only three numbers are fitted: how strongly people leave in general, how strongly in the opening,
and how much weak signals count. Each starts at 1, which means "as written in heuristic.toml", and
is pulled back towards 1, so a few reels can only nudge them.
"""

from collections.abc import Sequence

import numpy as np
from scipy.optimize import least_squares

from vod_model.curves import Array, Curve, Reel, weighted
from vod_model.heuristic import assess, load_config, opening_hazard
from vod_model.schema import Calibration

# Two reels that measure the same can still differ by about this share, because the rules know
# nothing about the topic, the creator or the audience. A guess: larger makes each reel count less.
NOISE = 0.20
# How far the numbers may move without strong evidence, on a log scale: 0.4 is about 1.5 times.
SPREAD = 0.4


class Fit:
    """The parts of one reel's hazard, kept apart so that fitting does not repeat the measuring."""

    def __init__(self, reel: Reel) -> None:
        rows = reel.features.seconds
        self.reel = reel
        self.lengths = np.array([r.length for r in rows])
        self.times = np.concatenate([[0.0], np.cumsum(self.lengths)])
        self.opening = np.array([opening_hazard(r.second) for r in rows])
        self.added = np.array([a.added for a in assess(reel.features)])

    def curve(self, multipliers: Array) -> Curve:
        config = load_config()
        base, opening, signals = multipliers
        hazards = np.minimum(config.max_hazard, base * config.base + opening * self.opening)
        hazards = np.minimum(config.max_hazard, hazards + signals * self.added)
        return Curve(self.times, np.concatenate([[1.0], np.cumprod((1 - hazards) ** self.lengths)]))


def fit(reels: Sequence[Fit]) -> Array:
    """The multipliers for base, opening and signals."""

    def errors(logs: Array) -> Array:
        multipliers = np.exp(logs)
        found = [weighted(r.curve(multipliers), r.reel) / NOISE for r in reels]
        return np.concatenate([*found, logs / SPREAD])

    return np.asarray(np.exp(least_squares(errors, np.zeros(3)).x))


def calibrate(reels: Sequence[Reel], version: int) -> Calibration:
    base, opening, signals = (round(float(x), 4) for x in fit([Fit(r) for r in reels]))
    return Calibration(
        version=version, reels=len(reels), base=base, opening=opening, signals=signals
    )
