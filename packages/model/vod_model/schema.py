from typing import Literal

from pydantic import BaseModel

SignalName = Literal["static_shot", "low_motion", "quiet", "no_message"]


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


class Prediction(BaseModel):
    source: str
    config_version: str
    points: list[CurvePoint]
    average_watch: float
    average_watch_low: float
    average_watch_high: float
    drops: list[Drop]
    """Largest first."""
