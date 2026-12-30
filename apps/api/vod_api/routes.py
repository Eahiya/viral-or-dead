import tempfile
from collections.abc import AsyncIterable, AsyncIterator
from datetime import datetime
from pathlib import Path
from typing import Annotated
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse
from fastapi.sse import EventSourceResponse
from pydantic import BaseModel, ConfigDict
from sqlalchemy import delete, update

from vod_analysis import Features, InvalidVideo, VideoInfo, probe
from vod_api import storage
from vod_api.content import Content, load_content
from vod_api.db import open_session
from vod_api.events import ChangeSource, get_changes
from vod_api.jobs import JobQueue, QueueUnavailable, get_queue
from vod_api.models import (
    ACTIVE,
    Analysis,
    CutRun,
    FixRun,
    LockedPrediction,
    RealResults,
    Stage,
    Status,
    StepResult,
)
from vod_model import Prediction

MAX_UPLOAD_BYTES = 200 * 1024 * 1024
UPLOAD_TYPE = "application/octet-stream"
LOST_JOB = "The analysis stopped before it finished. Run it again."
QUEUE_DOWN = "The job queue is not running."

router = APIRouter(prefix="/analyses")
QueueDep = Annotated[JobQueue, Depends(get_queue)]
ChangesDep = Annotated[ChangeSource, Depends(get_changes)]


class AnalysisOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    created_at: datetime
    filename: str
    video: VideoInfo
    status: Status
    stage: Stage | None
    progress: float
    error: str | None
    features: Features | None
    prediction: Prediction | None


class ProgressOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    status: Status
    stage: Stage | None
    progress: float
    error: str | None


def find(analysis_id: UUID) -> Analysis:
    with open_session() as session:
        row = session.get(Analysis, analysis_id)
    if row is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "This analysis does not exist.")
    return row


async def receive(chunks: AsyncIterator[bytes], target: Path) -> None:
    """Write the upload to disk, stopping as soon as it passes the limit."""
    received = 0
    with target.open("wb") as file:
        async for chunk in chunks:
            received += len(chunk)
            if received > MAX_UPLOAD_BYTES:
                raise HTTPException(
                    status.HTTP_413_CONTENT_TOO_LARGE, "This file is larger than 200 MB."
                )
            file.write(chunk)


def create(upload: Path, filename: str, queue: JobQueue) -> AnalysisOut:
    try:
        info = probe(upload)
    except InvalidVideo as error:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(error)) from error

    printable = "".join(c for c in filename if c.isprintable())[:200] or "Untitled video"
    row = Analysis(id=uuid4(), filename=printable, video=info.model_dump(), status="queued")
    files = storage.get_storage()
    try:
        files.put(row.video_key, upload)
        with open_session() as session, session.begin():
            session.add(row)
        queue.enqueue(row.id, "analysis")
    except Exception as error:
        remove(row)
        if isinstance(error, QueueUnavailable):
            raise HTTPException(
                status.HTTP_503_SERVICE_UNAVAILABLE,
                f"{QUEUE_DOWN} The video was not kept. Try again soon.",
            ) from error
        raise
    return AnalysisOut.model_validate(find(row.id))


def remove(row: Analysis) -> None:
    # Files first: if this fails, the row is still there and deleting can be tried again.
    storage.get_storage().delete_folder(row.folder)
    with open_session() as session, session.begin():
        session.execute(delete(CutRun).where(CutRun.analysis_id == row.id))
        session.execute(delete(FixRun).where(FixRun.analysis_id == row.id))
        session.execute(delete(StepResult).where(StepResult.analysis_id == row.id))
        # A locked prediction stays on the scoreboard with its results, so misses cannot vanish.
        if session.get(LockedPrediction, row.id) is None:
            session.execute(delete(RealResults).where(RealResults.analysis_id == row.id))
        session.execute(delete(Analysis).where(Analysis.id == row.id))
    # Again, for a new cut that the worker stored in between. It cannot store one after this.
    storage.get_storage().delete_folder(row.folder)


@router.post("", status_code=status.HTTP_201_CREATED)
async def upload_video(
    request: Request, filename: Annotated[str, Query(max_length=1000)], queue: QueueDep
) -> AnalysisOut:
    """The request body is the video itself, so the size limit applies while it arrives."""
    # Browsers must ask permission (CORS) before sending this type from another website.
    if request.headers.get("content-type") != UPLOAD_TYPE:
        raise HTTPException(
            status.HTTP_415_UNSUPPORTED_MEDIA_TYPE, f"Send the video as {UPLOAD_TYPE}."
        )
    with tempfile.TemporaryDirectory(prefix="vod-upload-") as folder:
        upload = Path(folder) / "upload"
        await receive(request.stream(), upload)
        return await run_in_threadpool(create, upload, filename, queue)


def current(analysis_id: UUID, queue: JobQueue) -> Analysis:
    """The stored row, after noticing a job that has crashed."""
    row = find(analysis_id)
    if row.status in ACTIVE and queue.is_lost(analysis_id, "analysis"):
        with open_session() as session, session.begin():
            # Only if still active: the worker may have finished since the row was read.
            session.execute(
                update(Analysis)
                .where(Analysis.id == analysis_id, Analysis.status.in_(ACTIVE))
                .values(status="failed", stage=None, error=LOST_JOB)
            )
        row = find(analysis_id)
    return row


@router.get("/{analysis_id}")
def read_analysis(analysis_id: UUID, queue: QueueDep) -> AnalysisOut:
    return AnalysisOut.model_validate(current(analysis_id, queue))


@router.get("/{analysis_id}/events", response_class=EventSourceResponse)
async def stream_progress(
    row: Annotated[Analysis, Depends(find)], queue: QueueDep, changes: ChangesDep
) -> AsyncIterable[ProgressOut]:
    """Server-Sent Events: the current state, then every change until the analysis ends."""
    sent: ProgressOut | None = None
    async for _ in changes(row.id):
        try:
            state = ProgressOut.model_validate(await run_in_threadpool(current, row.id, queue))
        except HTTPException:
            return  # Deleted. The page asks for the report again and learns that it is gone.
        if state != sent:
            yield state
            sent = state
        if state.status not in ACTIVE:
            return


@router.post("/{analysis_id}/retry")
def retry_analysis(analysis_id: UUID, queue: QueueDep) -> AnalysisOut:
    """Run a failed analysis again. Finished steps are not repeated."""
    row = find(analysis_id)
    with open_session() as session, session.begin():
        restarted = session.scalar(
            update(Analysis)
            .where(Analysis.id == analysis_id, Analysis.status == "failed")
            .values(status="queued", stage=None, progress=0, error=None)
            .returning(Analysis.id)
        )
    if restarted is None:
        raise HTTPException(status.HTTP_409_CONFLICT, "Only a failed analysis can run again.")
    try:
        queue.enqueue(analysis_id, "analysis")
    except QueueUnavailable as error:
        with open_session() as session, session.begin():
            session.execute(
                update(Analysis)
                .where(Analysis.id == analysis_id)
                .values(status="failed", error=row.error)
            )
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE, f"{QUEUE_DOWN} Try again soon."
        ) from error
    return AnalysisOut.model_validate(find(analysis_id))


@router.get("/{analysis_id}/content")
def read_content(row: Annotated[Analysis, Depends(find)]) -> Content:
    return load_content(row.id)


@router.get("/{analysis_id}/video")
def read_video(analysis_id: UUID) -> FileResponse:
    path = storage.get_storage().local_path(find(analysis_id).video_key)
    if not path.is_file():
        raise HTTPException(status.HTTP_404_NOT_FOUND, "The video file is missing.")
    return FileResponse(
        path,
        media_type="video/mp4",
        headers={"X-Content-Type-Options": "nosniff", "Cache-Control": "private"},
    )


@router.delete("/{analysis_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_analysis(analysis_id: UUID) -> None:
    remove(find(analysis_id))
