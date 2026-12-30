"""The new cut: starting it, following it, watching it and downloading it."""

from collections.abc import AsyncIterable
from pathlib import PurePath
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import FileResponse
from fastapi.sse import EventSourceResponse
from pydantic import BaseModel, ConfigDict

from vod_agent import Report, Simulation
from vod_api import storage
from vod_api.db import open_session
from vod_api.events import ChangeSource, get_changes
from vod_api.jobs import JobQueue, QueueUnavailable, get_queue
from vod_api.models import Analysis, CutRun, CutStage, FixRun, Status
from vod_api.runs import current, follow, start
from vod_model import Prediction

LOST_JOB = "Making the new cut stopped before it finished. Start it again."
NOT_STARTED = "The new cut could not be started, because the job queue is not running."

router = APIRouter(prefix="/analyses/{analysis_id}/cut")
QueueDep = Annotated[JobQueue, Depends(get_queue)]


class CutOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    status: Status
    stage: CutStage | None
    progress: float
    error: str | None
    prediction: Prediction | None
    """Predicted from the finished file, not from the quick copy that tested the edit."""
    comparison: Simulation | None


def current_cut(analysis_id: UUID, queue: JobQueue) -> CutOut | None:
    run = current(CutRun, analysis_id, "cut", queue, LOST_JOB)
    return CutOut.model_validate(run) if run else None


@router.get("")
def read_cut(analysis_id: UUID, queue: QueueDep) -> CutOut | None:
    return current_cut(analysis_id, queue)


@router.post("", status_code=status.HTTP_202_ACCEPTED)
def make_cut(analysis_id: UUID, queue: QueueDep) -> CutOut | None:
    """Make the new cut, unless it is there or on its way."""
    run = current_cut(analysis_id, queue)
    if run and run.status != "failed":
        return run
    with open_session() as session:
        fixes = session.get(FixRun, analysis_id)
    report = Report.model_validate(fixes.report) if fixes and fixes.report else None
    if report is None or report.combined is None:
        raise HTTPException(status.HTTP_409_CONFLICT, "There is no tested edit to make a cut from.")
    new = CutRun(
        analysis_id=analysis_id,
        status="queued",
        stage=None,
        progress=0,
        error=None,
        prediction=None,
        comparison=None,
    )
    try:
        start(new, "cut", queue, NOT_STARTED)
    except QueueUnavailable as error:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, NOT_STARTED) from error
    return current_cut(analysis_id, queue)


@router.get("/events", response_class=EventSourceResponse)
async def stream_cut(
    first: Annotated[CutOut | None, Depends(read_cut)],
    analysis_id: UUID,
    queue: QueueDep,
    changes: Annotated[ChangeSource, Depends(get_changes)],
) -> AsyncIterable[CutOut]:
    async for state in follow(analysis_id, changes, lambda: current_cut(analysis_id, queue)):
        yield state


@router.get("/video")
def read_cut_video(analysis_id: UUID, save: bool = False) -> FileResponse:
    with open_session() as session:
        row = session.get(Analysis, analysis_id)
        run = session.get(CutRun, analysis_id)
    path = storage.get_storage().local_path(row.cut_key) if row else None
    if row is None or path is None or run is None or run.status != "done" or not path.is_file():
        raise HTTPException(status.HTTP_404_NOT_FOUND, "There is no new cut of this video.")
    how: Literal["attachment", "inline"] = "attachment" if save else "inline"
    return FileResponse(
        path,
        media_type="video/mp4",
        # Only a suggestion to the browser. The stored file keeps its random name.
        filename=f"{PurePath(row.filename).stem or 'video'} new cut.mp4",
        content_disposition_type=how,
        # Searching for fixes again can replace the file at this address.
        headers={"X-Content-Type-Options": "nosniff", "Cache-Control": "private, no-cache"},
    )
