"""What Instagram reported for a reel after it was posted. Typed in by the creator."""

from itertools import pairwise
from typing import Self

from pydantic import BaseModel, ConfigDict, Field, model_validator


class RetentionPoint(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)

    time: float = Field(ge=0)
    share: float = Field(ge=0, le=1)


class Insights(BaseModel):
    """Any mix of three measurements. Shares run from 0 to 1."""

    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)

    average_watch: float | None = Field(default=None, gt=0, le=3600)
    """In seconds. It can be longer than the video, because Instagram counts replays."""
    skip_rate: float | None = Field(default=None, ge=0, le=1)
    skip_second: float = Field(default=3.0, gt=0)
    """The moment the skip rate is about."""
    retention: list[RetentionPoint] | None = Field(default=None, min_length=1, max_length=200)
    """The retention graph, or a part of it."""

    @model_validator(mode="after")
    def check(self) -> Self:
        if self.average_watch is None and self.skip_rate is None and self.retention is None:
            raise ValueError("Enter at least one result.")
        if self.retention is not None:
            if any(b.time <= a.time for a, b in pairwise(self.retention)):
                raise ValueError("The times in the graph must go up from one point to the next.")
            if self.retention[-1].time == 0:
                raise ValueError("The graph needs a point after 0 seconds.")
        return self

    def check_against(self, duration: float) -> None:
        """Raise ValueError if these results cannot belong to a video this long."""
        if self.skip_rate is not None and self.skip_second >= duration:
            raise ValueError(f"The skip rate must be about a moment before {duration:.1f} s.")
        # Instagram rounds the length up to a whole second.
        if self.retention is not None and self.retention[-1].time > duration + 1:
            raise ValueError(f"The graph goes past the end of the video ({duration:.1f} s).")
