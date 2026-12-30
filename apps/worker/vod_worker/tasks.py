import logging
from typing import Any
from uuid import UUID

from sqlalchemy import CursorResult, update

from vod_analysis import VideoInfo, build_rows, extract_audio, extract_visuals
from vod_api import storage
from vod_api.db import open_session
from vod_api.models import Analysis
from vod_model import predict

logger = logging.getLogger(__name__)

FAILED = "The video could not be analysed. It may be damaged; export it again and retry."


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


def analyse(job_id: str) -> None:
    analysis_id = UUID(job_id)
    try:
        run(analysis_id)
    except Deleted:
        logger.info("Analysis %s was deleted while running", analysis_id)
    except Exception:
        logger.exception("Analysis %s failed", analysis_id)
        try:
            save(analysis_id, status="failed", stage=None, error=FAILED)
        except Deleted:
            logger.info("Analysis %s was deleted while running", analysis_id)


def run(analysis_id: UUID) -> None:
    with open_session() as session:
        row = session.get(Analysis, analysis_id)
    if row is None:
        raise Deleted
    path = storage.get_storage().local_path(row.video_key)
    info = VideoInfo.model_validate(row.video)

    save(analysis_id, status="running", stage="visuals")
    visuals = extract_visuals(path, info)
    save(analysis_id, stage="audio")
    loudness = extract_audio(path, info)
    save(analysis_id, stage="prediction")
    rows = build_rows(info.duration, visuals.cuts, visuals.motion, loudness)
    prediction = predict(rows)
    save(
        analysis_id,
        status="done",
        stage=None,
        features=[r.model_dump() for r in rows],
        prediction=prediction.model_dump(),
    )
