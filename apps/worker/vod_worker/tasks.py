import logging
import time
from typing import Any
from uuid import UUID

from sqlalchemy import CursorResult, update

from vod_analysis import Features, StepName, VideoInfo, measure
from vod_api import storage
from vod_api.db import open_session
from vod_api.events import announce
from vod_api.jobs import get_redis
from vod_api.models import Analysis, Stage, StepResult
from vod_model import predict

logger = logging.getLogger(__name__)

FAILED = "The video could not be analysed. Run it again, or export the video afresh."
# Often enough to look live, rarely enough not to slow the analysis down.
PROGRESS_SECONDS = 0.3


class Deleted(Exception):
    """The person deleted the analysis while it was running."""


def save(analysis_id: UUID, **values: Any) -> None:
    with open_session() as session, session.begin():
        result = session.execute(
            update(Analysis).where(Analysis.id == analysis_id).values(**values)
        )
        assert isinstance(result, CursorResult)  # noqa: S101  narrows the type for rowcount
        if result.rowcount == 0:
            raise Deleted
    announce(get_redis(), analysis_id)


class StoredSteps:
    """Step results in the database, so a second run skips what the first one finished."""

    def __init__(self, analysis_id: UUID) -> None:
        self.analysis_id = analysis_id

    def get(self, step: str, version: str) -> dict[str, Any] | None:
        with open_session() as session:
            stored = session.get(StepResult, (self.analysis_id, step))
        return stored.data if stored is not None and stored.version == version else None

    def put(self, step: str, version: str, data: dict[str, Any]) -> None:
        with open_session() as session, session.begin():
            # The lock stops a delete from slipping in between and leaving this row behind.
            if session.get(Analysis, self.analysis_id, with_for_update=True) is None:
                raise Deleted
            session.merge(
                StepResult(analysis_id=self.analysis_id, step=step, version=version, data=data)
            )


class ProgressReporter:
    def __init__(self, analysis_id: UUID) -> None:
        self.analysis_id = analysis_id
        self.stage: Stage | None = None
        self.saved_at = 0.0

    def __call__(self, stage: StepName, share: float) -> None:
        now = time.monotonic()
        if stage == self.stage and now - self.saved_at < PROGRESS_SECONDS:
            return
        self.stage, self.saved_at = stage, now
        save(self.analysis_id, status="running", stage=stage, progress=round(share, 3))


def analyse(job_id: str) -> None:
    analysis_id = UUID(job_id)
    try:
        run(analysis_id)
    except Deleted:
        logger.info("Analysis %s was deleted while running", analysis_id)
    except Exception:
        logger.exception("Analysis %s failed", analysis_id)
        try:
            save(analysis_id, status="failed", stage=None, progress=0, error=FAILED)
        except Deleted:
            logger.info("Analysis %s was deleted while running", analysis_id)


def run(analysis_id: UUID) -> None:
    with open_session() as session:
        row = session.get(Analysis, analysis_id)
    if row is None:
        raise Deleted
    features: Features = measure(
        storage.get_storage().local_path(row.video_key),
        VideoInfo.model_validate(row.video),
        StoredSteps(analysis_id),
        ProgressReporter(analysis_id),
    )
    save(analysis_id, stage="prediction", progress=0)
    prediction = predict(features)
    save(
        analysis_id,
        status="done",
        stage=None,
        progress=0,
        features=features.model_dump(),
        prediction=prediction.model_dump(),
    )
