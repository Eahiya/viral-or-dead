from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from vod_analysis.edits import AnyOperation
from vod_model import Evidence

MAX_FIXES = 3
CAVEAT = (
    "Every gain is an estimate from the same rules that drew the curve. "
    "It has not been proved that an edit keeps real viewers watching."
)


class Step(BaseModel):
    """One tool call, for the trace. The finding is written by our code from the tool's result."""

    tool: str
    action: str
    input: dict[str, Any]
    time: float | None = None
    """The moment in the video that this step is about."""
    finding: str | None = None
    """None while the step is still running."""
    ok: bool = True


class Simulation(BaseModel):
    """What the model predicts for an edited copy."""

    operations: list[AnyOperation]
    duration: float
    score: float
    average_watch: float
    from_length: float
    """The part of the score change that any video would get from its new length."""
    gain: float
    """The rest of the score change. This is what decides whether an edit is worth keeping."""


class FixDraft(BaseModel):
    """One fix as submitted, before it is checked."""

    model_config = ConfigDict(extra="forbid")

    second: int = Field(ge=0, description="The weak second this fix is about.")
    cause: str = Field(
        min_length=5, max_length=240, description="Why viewers may leave there, in plain words."
    )
    change: str = Field(
        min_length=5, max_length=160, description="What to do about it, as an instruction."
    )
    operations: list[AnyOperation] = Field(
        max_length=4,
        description="The edit that does it. Empty if only new footage or sound can fix it.",
    )


class Fix(FixDraft):
    evidence: list[Evidence]
    """What was measured in that second. Attached by our code, never written by the agent."""
    gain: float | None
    """What this fix adds to the ones before it. None if it was not tested on its own."""


class Report(BaseModel):
    source: str
    note: str | None = None
    fixes: list[Fix]
    """Best first. Together their operations are the combined edit."""
    before: float
    """The predicted score of the original."""
    combined: Simulation | None
    caveat: str = CAVEAT


class Usage(BaseModel):
    requests: int = 0
    input_tokens: int = 0
    output_tokens: int = 0

    @property
    def total(self) -> int:
        return self.input_tokens + self.output_tokens
