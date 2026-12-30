"""One prediction against what really happened."""

import numpy as np
from pydantic import BaseModel

from vod_model.curves import predicted_curve
from vod_model.insights import Insights
from vod_model.schema import Prediction


class Outcome(BaseModel):
    predicted_skip: float | None
    """The predicted share gone by the second of the skip rate."""
    inside: bool
    """Whether the main result landed in the predicted range."""
    judged_by: str


def outcome(prediction: Prediction, insights: Insights) -> Outcome:
    """Judged by average watch time if known, then skip rate, then the graph's last point."""
    curve = predicted_curve(prediction)
    end = prediction.points[-1].time
    gone = None
    if insights.skip_rate is not None:
        gone = round(1 - float(curve.at(insights.skip_second)), 4)
    if insights.average_watch is not None:
        real = min(insights.average_watch, end)
        inside = prediction.average_watch_low <= real <= prediction.average_watch_high
        return Outcome(predicted_skip=gone, inside=inside, judged_by="average watch time")
    if insights.skip_rate is not None:
        inside = within(prediction, insights.skip_second, 1 - insights.skip_rate)
        return Outcome(predicted_skip=gone, inside=inside, judged_by="skip rate")
    assert insights.retention is not None  # noqa: S101  (Insights holds at least one result.)
    last = insights.retention[-1]
    inside = within(prediction, last.time, last.share)
    return Outcome(predicted_skip=None, inside=inside, judged_by="last point of the graph")


def within(prediction: Prediction, time: float, share: float) -> bool:
    low, high = (
        float(np.interp(time, [p.time for p in prediction.points], values))
        for values in (
            [p.low for p in prediction.points],
            [p.high for p in prediction.points],
        )
    )
    return low <= share <= high
