"""Starting, reading and following the search for fixes."""

from collections.abc import AsyncIterable
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.sse import EventSourceResponse
from pydantic import BaseModel, ConfigDict
from sqlalchemy import delete

from vod_agent import Report, Step
from vod_api.db import open_session
from vod_api.events import ChangeSource, get_changes
from vod_api.jobs import JobQueue, QueueUnavailable, get_queue
from vod_api.models import ACTIVE, Analysis, CutRun, FixRun, Status
from vod_api.runs import current, follow, start

LOST_JOB = "The search for fixes stopped before it finished. Start it again."
NOT_STARTED = "The search for fixes could not start, because the job queue is not running."

router = APIRouter(prefix="/analyses/{analysis_id}/fixes")
QueueDep = Annotated[JobQueue, Depends(get_queue)]


class FixesOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    status: Status
    error: str | None
    steps: list[Step]
    report: Report | None


def start_fixes(analysis_id: UUID, queue: JobQueue) -> None:
    # A new search can end with another edit, so a cut made from the last one no longer fits.
    with open_session() as session, session.begin():
        session.execute(delete(CutRun).where(CutRun.analysis_id == analysis_id))
    run = FixRun(
        analysis_id=analysis_id, status="queued", error=None, steps=[], report=None, usage=None
    )
    start(run, "fixes", queue, NOT_STARTED)


def current_fixes(analysis_id: UUID, queue: JobQueue) -> FixesOut | None:
    run = current(FixRun, analysis_id, "fixes", queue, LOST_JOB)
    return FixesOut.model_validate(run) if run else None


@router.get("")
def read_fixes(analysis_id: UUID, queue: QueueDep) -> FixesOut | None:
    return current_fixes(analysis_id, queue)


@router.post("", status_code=status.HTTP_202_ACCEPTED)
def look_for_fixes(analysis_id: UUID, queue: QueueDep) -> FixesOut | None:
    run = current_fixes(analysis_id, queue)
    with open_session() as session:
        row = session.get(Analysis, analysis_id)
    if row is None or row.status != "done":
        raise HTTPException(status.HTTP_409_CONFLICT, "The analysis has to finish first.")
    if run and run.status in ACTIVE:
        raise HTTPException(status.HTTP_409_CONFLICT, "The search for fixes is already running.")
    try:
        start_fixes(analysis_id, queue)
    except QueueUnavailable as error:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, NOT_STARTED) from error
    return current_fixes(analysis_id, queue)


@router.get("/events", response_class=EventSourceResponse)
async def stream_fixes(
    first: Annotated[FixesOut | None, Depends(read_fixes)],
    analysis_id: UUID,
    queue: QueueDep,
    changes: Annotated[ChangeSource, Depends(get_changes)],
) -> AsyncIterable[FixesOut]:
    """Server-Sent Events: the whole run so far, after every step until it ends."""
    async for state in follow(analysis_id, changes, lambda: current_fixes(analysis_id, queue)):
        yield state
