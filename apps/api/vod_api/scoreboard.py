"""Locked predictions against reality, and the calibration that learns from it."""

from datetime import UTC, datetime
from uuid import UUID

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from vod_analysis import Features
from vod_api.db import open_session
from vod_api.models import Analysis, CalibrationRun, LockedPrediction, RealResults
from vod_model import (
    Calibration,
    Evaluation,
    Insights,
    Outcome,
    Prediction,
    Reel,
    calibrate,
    evaluate,
    outcome,
)

# Fewer reels than this say more about the reels than about the rules.
MIN_REELS = 10

router = APIRouter()


class Entry(BaseModel):
    id: UUID
    title: str
    locked_at: datetime
    video_deleted: bool
    prediction: Prediction
    insights: Insights | None
    results_at: datetime | None
    outcome: Outcome | None


class CalibrationOut(BaseModel):
    created_at: datetime
    calibration: Calibration
    evaluation: Evaluation
    in_use: bool


class Scoreboard(BaseModel):
    entries: list[Entry]
    """Every locked prediction, newest first."""
    reels_with_results: int
    """How many reels a calibration could learn from now."""
    min_reels: int
    latest: CalibrationOut | None


def latest_run() -> CalibrationRun | None:
    with open_session() as session:
        return session.scalar(
            select(CalibrationRun).order_by(CalibrationRun.version.desc()).limit(1)
        )


def current_calibration() -> Calibration | None:
    """What new predictions use. None means the rules as written."""
    run = latest_run()
    return Calibration.model_validate(run.calibration) if run and run.in_use else None


def describe(run: CalibrationRun) -> CalibrationOut:
    return CalibrationOut(
        created_at=run.created_at,
        calibration=Calibration.model_validate(run.calibration),
        evaluation=Evaluation.model_validate(run.evaluation),
        in_use=run.in_use,
    )


@router.get("/scoreboard")
def read_scoreboard() -> Scoreboard:
    with open_session() as session:
        rows = session.execute(
            select(LockedPrediction, RealResults, Analysis.id)
            .outerjoin(RealResults, RealResults.analysis_id == LockedPrediction.analysis_id)
            .outerjoin(Analysis, Analysis.id == LockedPrediction.analysis_id)
            .order_by(LockedPrediction.locked_at.desc())
        ).all()
        usable = session.scalar(
            select(func.count())
            .select_from(RealResults)
            .join(Analysis, Analysis.id == RealResults.analysis_id)
        )
    entries = []
    for locked, real, video in rows:
        prediction = Prediction.model_validate(locked.prediction)
        insights = Insights.model_validate(real.data) if real else None
        entries.append(
            Entry(
                id=locked.analysis_id,
                title=locked.title,
                locked_at=locked.locked_at,
                video_deleted=video is None,
                prediction=prediction,
                insights=insights,
                results_at=real.updated_at if real else None,
                outcome=outcome(prediction, insights) if insights else None,
            )
        )
    run = latest_run()
    return Scoreboard(
        entries=entries,
        reels_with_results=usable or 0,
        min_reels=MIN_REELS,
        latest=describe(run) if run else None,
    )


@router.post("/calibrations", status_code=status.HTTP_201_CREATED)
def run_calibration() -> CalibrationOut:
    """Learn from every reel with results. Used for new predictions only if it beats the rules."""
    with open_session() as session:
        rows = session.execute(
            select(Analysis.features, RealResults.data)
            .join(RealResults, RealResults.analysis_id == Analysis.id)
            .where(Analysis.features.is_not(None))
            .order_by(Analysis.created_at)
        ).all()
        version = (session.scalar(select(func.max(CalibrationRun.version))) or 0) + 1
    if len(rows) < MIN_REELS:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            f"This needs real results for at least {MIN_REELS} reels. There are {len(rows)}.",
        )
    reels = [Reel(Features.model_validate(f), Insights.model_validate(d)) for f, d in rows]
    evaluation = evaluate(reels)
    run = CalibrationRun(
        version=version,
        created_at=datetime.now(UTC),
        calibration=calibrate(reels, version).model_dump(),
        evaluation=evaluation.model_dump(),
        in_use=evaluation.helps,
    )
    result = describe(run)
    try:
        with open_session() as session, session.begin():
            session.add(run)
    except IntegrityError as error:
        raise HTTPException(
            status.HTTP_409_CONFLICT, "Another calibration just finished. Reload the page."
        ) from error
    return result
