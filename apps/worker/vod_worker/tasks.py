import logging
import tempfile
import time
from collections.abc import Callable
from functools import partial
from pathlib import Path
from typing import Any
from uuid import UUID

from sqlalchemy import CursorResult, Update, update

from vod_agent import AgentConfig, Case, NoCache, Report, Step, Usage, compare, find_fixes
from vod_analysis import Features, VideoInfo, measure, probe
from vod_analysis.edits import compile_plan, render_final
from vod_analysis.text import ScreenText
from vod_api import storage
from vod_api.content import load_content
from vod_api.db import open_session
from vod_api.events import announce
from vod_api.fixes import start_fixes
from vod_api.jobs import QueueUnavailable, get_queue, get_redis
from vod_api.models import Analysis, CutRun, CutStage, FixRun, StepResult
from vod_api.scoreboard import current_calibration
from vod_api.settings import get_settings
from vod_model import Prediction, predict

logger = logging.getLogger(__name__)

FAILED = "The video could not be analysed. Run it again, or export the video afresh."
FIXES_FAILED = "Looking for fixes failed. The report above is not affected."
CUT_FAILED = "The new cut could not be made. Your original video is not affected."
# Often enough to look live, rarely enough not to slow the analysis down.
PROGRESS_SECONDS = 0.3


class Deleted(Exception):
    """The person deleted the analysis while it was running."""


def save(analysis_id: UUID, **values: Any) -> None:
    write(update(Analysis).where(Analysis.id == analysis_id).values(**values), analysis_id)


def save_run(analysis_id: UUID, **values: Any) -> None:
    write(update(FixRun).where(FixRun.analysis_id == analysis_id).values(**values), analysis_id)


def save_cut(analysis_id: UUID, **values: Any) -> None:
    write(update(CutRun).where(CutRun.analysis_id == analysis_id).values(**values), analysis_id)


def write(change: Update, analysis_id: UUID) -> None:
    with open_session() as session, session.begin():
        result = session.execute(change)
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
    def __init__(self, save: Callable[..., None]) -> None:
        self.save = save
        self.stage: CutStage | None = None
        self.saved_at = 0.0

    def __call__(self, stage: CutStage, share: float) -> None:
        now = time.monotonic()
        if stage == self.stage and now - self.saved_at < PROGRESS_SECONDS:
            return
        self.stage, self.saved_at = stage, now
        self.save(status="running", stage=stage, progress=round(share, 3))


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
    with storage.get_storage().local_copy(row.video_key) as path:
        features: Features = measure(
            path,
            VideoInfo.model_validate(row.video),
            StoredSteps(analysis_id),
            ProgressReporter(partial(save, analysis_id)),
        )
    save(analysis_id, stage="prediction", progress=0)
    prediction = predict(features, current_calibration())
    save(analysis_id, features=features.model_dump(), prediction=prediction.model_dump())
    # Queued before the report opens, so that the page always finds a run to follow.
    try:
        start_fixes(analysis_id, get_queue())
    except QueueUnavailable:
        logger.warning("Could not queue the search for fixes; the report offers to start it")
    save(analysis_id, status="done", stage=None, progress=0)


def look_for_fixes(analysis_id: str) -> None:
    video_id = UUID(analysis_id)
    try:
        run_fixes(video_id)
    except Deleted:
        logger.info("Analysis %s was deleted while looking for fixes", video_id)
    except Exception:
        logger.exception("Looking for fixes for %s failed", video_id)
        try:
            save_run(video_id, status="failed", error=FIXES_FAILED)
        except Deleted:
            logger.info("Analysis %s was deleted while looking for fixes", video_id)


def run_fixes(analysis_id: UUID) -> None:
    with open_session() as session:
        row = session.get(Analysis, analysis_id)
    if row is None:
        raise Deleted
    with storage.get_storage().local_copy(row.video_key) as path:
        search(row, path)


def search(row: Analysis, path: Path) -> None:
    analysis_id = row.id
    content = load_content(analysis_id)
    case = Case(
        path=path,
        info=VideoInfo.model_validate(row.video),
        features=Features.model_validate(row.features),
        prediction=Prediction.model_validate(row.prediction),
        cuts=content.cuts,
        speech=content.speech,
        text=content.text or ScreenText(samples=[]),
    )

    def show(steps: list[Step]) -> None:
        save_run(analysis_id, status="running", steps=[s.model_dump(mode="json") for s in steps])

    settings = get_settings()
    key = settings.anthropic_api_key.get_secret_value()
    usage = Usage()
    try:
        report = find_fixes(
            case, AgentConfig(key, settings.anthropic_model) if key else None, show, usage
        )
    finally:
        if usage.requests:
            logger.info("Fixes for %s used %s", analysis_id, usage)
            save_run(analysis_id, usage=usage.model_dump())
    save_run(analysis_id, status="done", report=report.model_dump(mode="json"))


def make_cut(analysis_id: str) -> None:
    video_id = UUID(analysis_id)
    try:
        run_cut(video_id)
    except Deleted:
        logger.info("The new cut of %s is no longer wanted", video_id)
    except Exception:
        logger.exception("Making the new cut of %s failed", video_id)
        try:
            save_cut(video_id, status="failed", stage=None, progress=0, error=CUT_FAILED)
        except Deleted:
            logger.info("The new cut of %s is no longer wanted", video_id)


def run_cut(analysis_id: UUID) -> None:
    with open_session() as session:
        row = session.get(Analysis, analysis_id)
        fixes = session.get(FixRun, analysis_id)
    if row is None or fixes is None or fixes.report is None:
        raise Deleted
    combined = Report.model_validate(fixes.report).combined
    if combined is None:
        raise Deleted
    info = VideoInfo.model_validate(row.video)
    report = ProgressReporter(partial(save_cut, analysis_id))
    report("rendering", 0)
    files = storage.get_storage()
    with tempfile.TemporaryDirectory(prefix="vod-cut-") as folder:
        made = Path(folder) / "cut.mp4"
        cut = compile_plan(combined.operations, info.duration)
        with files.local_copy(row.video_key) as source:
            render_final(source, info, cut, made, partial(report, "rendering"))
        # The finished file is measured, so the comparison is about what can be downloaded.
        new_info = probe(made)
        before = Prediction.model_validate(row.prediction)
        measured = measure(made, new_info, NoCache(), report)
        prediction = predict(measured, before.calibration)
        with open_session() as session, session.begin():
            # The lock stops a delete from slipping in between and leaving the file behind.
            if session.get(CutRun, analysis_id, with_for_update=True) is None:
                raise Deleted
            files.put(row.cut_key, made)
    comparison = compare(
        combined.operations,
        before,
        info.duration,
        prediction,
        new_info.duration,
    )
    save_cut(
        analysis_id,
        status="done",
        stage=None,
        progress=0,
        prediction=prediction.model_dump(),
        comparison=comparison.model_dump(mode="json"),
    )
