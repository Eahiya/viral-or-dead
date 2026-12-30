from datetime import UTC, datetime
from typing import Any, Literal
from uuid import UUID

from sqlalchemy import DateTime, ForeignKey, String
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column
from sqlalchemy.types import JSON

from vod_analysis import StepName

Status = Literal["queued", "running", "done", "failed"]
Stage = StepName | Literal["prediction"]
CutStage = Literal["rendering"] | Stage
Job = Literal["analysis", "fixes", "cut"]
ACTIVE: tuple[Status, ...] = ("queued", "running")


class Base(DeclarativeBase):
    """Parent of every table model. Alembic reads its metadata."""


class Analysis(Base):
    __tablename__ = "analyses"

    id: Mapped[UUID] = mapped_column(primary_key=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(UTC)
    )
    filename: Mapped[str] = mapped_column(String(200))
    """What the person called the file. Shown as text, never used as a path."""
    video: Mapped[dict[str, Any]] = mapped_column(JSON)
    status: Mapped[Status] = mapped_column(String(20))
    stage: Mapped[Stage | None] = mapped_column(String(20))
    progress: Mapped[float] = mapped_column(default=0.0)
    """Share of the current stage that is finished."""
    error: Mapped[str | None] = mapped_column(String(500))
    features: Mapped[dict[str, Any] | None] = mapped_column(JSON(none_as_null=True))
    prediction: Mapped[dict[str, Any] | None] = mapped_column(JSON(none_as_null=True))

    @property
    def folder(self) -> str:
        """Holds the video and everything made from it, so deleting it deletes both."""
        return str(self.id)

    @property
    def video_key(self) -> str:
        return f"{self.folder}/source.mp4"

    @property
    def cut_key(self) -> str:
        return f"{self.folder}/cut.mp4"


class StepResult(Base):
    """What one step measured, kept so that running an analysis again skips finished work."""

    __tablename__ = "step_results"

    analysis_id: Mapped[UUID] = mapped_column(
        ForeignKey("analyses.id", ondelete="CASCADE"), primary_key=True
    )
    step: Mapped[str] = mapped_column(String(20), primary_key=True)
    version: Mapped[str] = mapped_column(String(100))
    data: Mapped[dict[str, Any]] = mapped_column(JSON)


class FixRun(Base):
    """The search for fixes for one video. Running it again replaces it."""

    __tablename__ = "fix_runs"

    analysis_id: Mapped[UUID] = mapped_column(
        ForeignKey("analyses.id", ondelete="CASCADE"), primary_key=True
    )
    status: Mapped[Status] = mapped_column(String(20))
    error: Mapped[str | None] = mapped_column(String(500))
    steps: Mapped[list[dict[str, Any]]] = mapped_column(JSON)
    """The trace: every tool call so far, with what it found."""
    report: Mapped[dict[str, Any] | None] = mapped_column(JSON(none_as_null=True))
    usage: Mapped[dict[str, Any] | None] = mapped_column(JSON(none_as_null=True))
    """Tokens spent on the AI agent."""


class CutRun(Base):
    """The new cut: the combined edit from the fixes, rendered from the original and measured."""

    __tablename__ = "cut_runs"

    analysis_id: Mapped[UUID] = mapped_column(
        ForeignKey("analyses.id", ondelete="CASCADE"), primary_key=True
    )
    status: Mapped[Status] = mapped_column(String(20))
    stage: Mapped[CutStage | None] = mapped_column(String(20))
    progress: Mapped[float] = mapped_column(default=0.0)
    error: Mapped[str | None] = mapped_column(String(500))
    prediction: Mapped[dict[str, Any] | None] = mapped_column(JSON(none_as_null=True))
    comparison: Mapped[dict[str, Any] | None] = mapped_column(JSON(none_as_null=True))
