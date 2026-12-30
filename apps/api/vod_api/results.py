"""Real results from Instagram, typed in or imported, and predictions locked before posting."""

import csv
import io
from datetime import UTC, datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session

from vod_analysis import VideoInfo
from vod_api.db import open_session
from vod_api.models import Analysis, LockedPrediction, RealResults, Status
from vod_api.routes import find
from vod_model import Insights, Prediction

MAX_CSV_BYTES = 1024 * 1024
MAX_PROBLEMS = 20
COLUMNS = (
    "id",
    "filename",
    "average_watch_seconds",
    "skip_rate_percent",
    "skip_second",
    "retention_percent",
)

router = APIRouter()


class ReelOut(BaseModel):
    """One line of the list: enough to find a video and to enter its results."""

    id: UUID
    created_at: datetime
    filename: str
    duration: float
    status: Status
    source: str | None
    score: float | None
    verdict: str | None
    locked_at: datetime | None
    insights: Insights | None


class LockOut(BaseModel):
    locked_at: datetime | None
    has_results: bool


def first_message(error: ValidationError) -> str:
    """Pydantic's first complaint in words a person can act on."""
    found = error.errors()[0]
    where = ".".join(str(part) for part in found["loc"])
    message = found["msg"].removeprefix("Value error, ")
    return f"{where}: {message}" if where else message


@router.get("/reels")
def list_reels() -> list[ReelOut]:
    """Every video, newest first."""
    with open_session() as session:
        rows = session.execute(
            select(Analysis, LockedPrediction.locked_at, RealResults.data)
            .outerjoin(LockedPrediction, LockedPrediction.analysis_id == Analysis.id)
            .outerjoin(RealResults, RealResults.analysis_id == Analysis.id)
            .order_by(Analysis.created_at.desc())
        ).all()
    return [
        ReelOut(
            id=row.id,
            created_at=row.created_at,
            filename=row.filename,
            duration=VideoInfo.model_validate(row.video).duration,
            status=row.status,
            source=(row.prediction or {}).get("source"),
            score=(row.prediction or {}).get("score"),
            verdict=(row.prediction or {}).get("verdict"),
            locked_at=locked_at,
            insights=None if data is None else Insights.model_validate(data),
        )
        for row, locked_at, data in rows
    ]


def store(session: Session, row: Analysis, insights: Insights) -> None:
    """Raises ValueError if the results cannot belong to this video."""
    if row.prediction is None:
        raise ValueError("Results can be entered once the video has been analysed.")
    insights.check_against(VideoInfo.model_validate(row.video).duration)
    session.merge(
        RealResults(
            analysis_id=row.id,
            updated_at=datetime.now(UTC),
            data=insights.model_dump(exclude_none=True),
        )
    )


@router.put("/analyses/{analysis_id}/insights")
def save_insights(analysis_id: UUID, insights: Insights) -> Insights:
    with open_session() as session, session.begin():
        # The lock keeps "locked before the results" true when both arrive together.
        row = session.get(Analysis, analysis_id, with_for_update=True)
        if row is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "This analysis does not exist.")
        try:
            store(session, row, insights)
        except ValueError as error:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(error)) from error
    return insights


@router.get("/analyses/{analysis_id}/lock")
def read_lock(row: Annotated[Analysis, Depends(find)]) -> LockOut:
    with open_session() as session:
        locked = session.get(LockedPrediction, row.id)
        return LockOut(
            locked_at=locked.locked_at if locked else None,
            has_results=session.get(RealResults, row.id) is not None,
        )


@router.post("/analyses/{analysis_id}/lock", status_code=status.HTTP_201_CREATED)
def lock_prediction(analysis_id: UUID) -> LockOut:
    """There is no way to change or remove a locked prediction, so a miss stays visible."""
    with open_session() as session, session.begin():
        row = session.get(Analysis, analysis_id, with_for_update=True)
        if row is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "This analysis does not exist.")
        if row.prediction is None:
            raise HTTPException(status.HTTP_409_CONFLICT, "There is no prediction to lock yet.")
        if session.get(RealResults, analysis_id) is not None:
            raise HTTPException(
                status.HTTP_409_CONFLICT,
                "The real results are already entered, so this would not be a prediction.",
            )
        if session.get(LockedPrediction, analysis_id) is not None:
            raise HTTPException(status.HTTP_409_CONFLICT, "This prediction is already locked.")
        locked_at = datetime.now(UTC)
        session.add(
            LockedPrediction(
                analysis_id=analysis_id,
                locked_at=locked_at,
                title=row.filename,
                prediction=Prediction.model_validate(row.prediction).model_dump(),
            )
        )
    return LockOut(locked_at=locked_at, has_results=False)


# ---- CSV ----


class ImportOut(BaseModel):
    imported: int


def percent(share: float) -> str:
    return f"{share * 100:g}"


def safe_cell(text: str) -> str:
    """Spreadsheets run cells that start like a formula. File names come from outside."""
    return f"'{text}" if text[:1] in ("=", "+", "-", "@", "\t", "\r") else text


@router.get("/reels.csv")
def export_csv() -> Response:
    """Every analysed video with the results entered so far. Fill it in and import it again."""
    target = io.StringIO()
    writer = csv.writer(target)
    writer.writerow(COLUMNS)
    for reel in list_reels():
        if reel.score is None:
            continue
        real = reel.insights
        graph = (real.retention if real else None) or []
        writer.writerow(
            [
                reel.id,
                safe_cell(reel.filename),
                f"{real.average_watch:g}" if real and real.average_watch else "",
                percent(real.skip_rate) if real and real.skip_rate is not None else "",
                f"{real.skip_second:g}" if real and real.skip_rate is not None else "",
                " ".join(f"{p.time:g}:{percent(p.share)}" for p in graph),
            ]
        )
    return Response(
        target.getvalue(),
        media_type="text/csv",
        headers={
            "Content-Disposition": 'attachment; filename="my reels.csv"',
            "Cache-Control": "private, no-cache",
        },
    )


def number(text: str, column: str) -> float:
    try:
        return float(text.strip().removesuffix("%"))
    except ValueError as error:
        raise ValueError(f"{column} is not a number.") from error


def share_of(text: str, column: str) -> float:
    value = number(text, column)
    if not 0 <= value <= 100:
        raise ValueError(f"{column} must be from 0 to 100.")
    return value / 100


def parse_graph(text: str) -> list[dict[str, float]]:
    points = []
    for part in text.replace(";", " ").split():
        time, colon, share = part.partition(":")
        if not colon:
            raise ValueError("retention_percent needs pairs such as 0:100 3:62 10:40.")
        points.append(
            {
                "time": number(time, "A time in retention_percent"),
                "share": share_of(share, "A share in retention_percent"),
            }
        )
    return points


def parse_row(row: dict[str, str]) -> Insights | None:
    """None when the row has no results. Raises ValueError with what is wrong."""
    given: dict[str, object] = {}
    if row["average_watch_seconds"]:
        given["average_watch"] = number(row["average_watch_seconds"], "average_watch_seconds")
    if row["skip_rate_percent"]:
        given["skip_rate"] = share_of(row["skip_rate_percent"], "skip_rate_percent")
        if row["skip_second"]:
            given["skip_second"] = number(row["skip_second"], "skip_second")
    if row["retention_percent"]:
        given["retention"] = parse_graph(row["retention_percent"])
    if not given:
        return None
    try:
        return Insights.model_validate(given)
    except ValidationError as error:
        raise ValueError(first_message(error)) from error


def match(session: Session, row: dict[str, str]) -> Analysis:
    if row["id"]:
        try:
            found = session.get(Analysis, UUID(row["id"]), with_for_update=True)
        except ValueError as error:
            raise ValueError("The id is not valid.") from error
        if found is None:
            raise ValueError("No video has this id.")
        return found
    if not row["filename"]:
        raise ValueError("Give an id or a filename.")
    named = session.scalars(
        select(Analysis).where(Analysis.filename == row["filename"]).with_for_update()
    ).all()
    if len(named) != 1:
        count = "No video has" if not named else f"{len(named)} videos have"
        raise ValueError(f"{count} this filename.{' Use the id.' if named else ''}")
    return named[0]


class ProblemsFound(Exception):
    def __init__(self, problems: list[str]) -> None:
        self.problems = problems


def import_rows(text: str) -> int:
    """All or nothing, so a file can be corrected and imported again without guessing."""
    reader = csv.DictReader(io.StringIO(text))
    names = [(name or "").strip().lower() for name in reader.fieldnames or []]
    if not {"id", "filename"} & set(names) or not set(COLUMNS[2:]) & set(names):
        raise ProblemsFound(["The first line must hold the column names. Download the file first."])
    reader.fieldnames = names
    problems: list[str] = []
    done: set[UUID] = set()
    with open_session() as session, session.begin():
        for raw in reader:
            row = {name: (raw.get(name) or "").strip() for name in COLUMNS}
            try:
                insights = parse_row(row)
                if insights is None:
                    continue
                analysis = match(session, row)
                if analysis.id in done:
                    raise ValueError("This video is in the file twice.")
                store(session, analysis, insights)
                done.add(analysis.id)
            except ValueError as error:
                problems.append(f"Line {reader.line_num}: {error}")
        if not done and not problems:
            problems.append("There are no results in this file.")
        if problems:
            raise ProblemsFound(problems)
    return len(done)


@router.post("/reels/import")
async def import_csv(request: Request) -> ImportOut:
    # Browsers must ask permission (CORS) before sending this type from another website.
    if request.headers.get("content-type", "").partition(";")[0] != "text/csv":
        raise HTTPException(status.HTTP_415_UNSUPPORTED_MEDIA_TYPE, "Send the file as text/csv.")
    body = bytearray()
    async for chunk in request.stream():
        body += chunk
        if len(body) > MAX_CSV_BYTES:
            raise HTTPException(status.HTTP_413_CONTENT_TOO_LARGE, "This file is larger than 1 MB.")
    try:
        # Spreadsheets like to put an invisible mark at the start.
        text = body.decode("utf-8-sig")
        return ImportOut(imported=await run_in_threadpool(import_rows, text))
    except (UnicodeDecodeError, csv.Error) as error:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, ["This is not a CSV file in UTF-8."]
        ) from error
    except ProblemsFound as found:
        more = len(found.problems) - MAX_PROBLEMS
        shown = found.problems[:MAX_PROBLEMS] + ([f"And {more} more."] if more > 0 else [])
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, shown) from found
