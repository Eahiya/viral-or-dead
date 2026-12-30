from datetime import UTC, datetime
from typing import Any, Literal
from uuid import UUID

from sqlalchemy import DateTime, String
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column
from sqlalchemy.types import JSON

Status = Literal["queued", "running", "done", "failed"]
Stage = Literal["visuals", "audio", "prediction"]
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
    error: Mapped[str | None] = mapped_column(String(500))
    features: Mapped[list[dict[str, Any]] | None] = mapped_column(JSON(none_as_null=True))
    prediction: Mapped[dict[str, Any] | None] = mapped_column(JSON(none_as_null=True))

    @property
    def folder(self) -> str:
        """Holds the video and everything made from it, so deleting it deletes both."""
        return str(self.id)

    @property
    def video_key(self) -> str:
        return f"{self.folder}/source.mp4"
