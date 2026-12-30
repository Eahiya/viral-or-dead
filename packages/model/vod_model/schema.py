from typing import Literal

from pydantic import BaseModel

SignalName = Literal["static_shot", "low_motion", "quiet", "no_message"]


Verdict = Literal["viral", "survives", "dead"]


class CurvePoint(BaseModel):
    time: float
    retention: float
    low: float
    high: float


class Evidence(BaseModel):
    signal: SignalName
    measured: str
    """The measurement behind the claim, for example "No cut for 5.0 s"."""


class Drop(BaseModel):
    second: int
    lost: float
    """Share of all viewers lost here because of the signals, beyond the usual loss."""
    evidence: list[Evidence]


class Calibration(BaseModel):
    """How real reels changed the rules. Each number multiplies one part of the hazard."""

    version: int
    reels: int
    """How many reels with real results it was fitted to."""
    base: float
    opening: float
    signals: float


class Prediction(BaseModel):
    source: str
    config_version: str
    calibration: Calibration | None = None
    """None for the rules as they were written."""
    points: list[CurvePoint]
    average_watch: float
    average_watch_low: float
    average_watch_high: float
    score: float
    """Predicted retention score: the share of the video an average viewer watches, from 0 to 1."""
    verdict: Verdict
    """A playful label for the score. It does not predict views."""
    drops: list[Drop]
    """Largest first."""
