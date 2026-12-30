"""Starting, reading and following the search for fixes."""

from collections.abc import AsyncIterable
from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.concurrency import run_in_threadpool
from fastapi.sse import EventSourceResponse
from pydantic import BaseModel, ConfigDict
from sqlalchemy import update

from vod_agent import Report, Step
from vod_api.db import open_session
from vod_api.events import ChangeSource, get_changes
from vod_api.jobs import JobQueue, QueueUnavailable, get_queue
from vod_api.models import ACTIVE, Analysis, FixRun, Status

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
    """Forget any earlier run and queue a new one."""
    with open_session() as session, session.begin():
        session.merge(
            FixRun(
                analysis_id=analysis_id,
                status="queued",
                error=None,
                steps=[],
                report=None,
                usage=None,
            )
        )
    try:
        queue.enqueue(analysis_id, "fixes")
    except QueueUnavailable:
        change(analysis_id, status="failed", error=NOT_STARTED)
        raise


def change(analysis_id: UUID, **values: Any) -> None:
    """Change a run that is still active. The worker may have finished it since it was read."""
    with open_session() as session, session.begin():
        session.execute(
            update(FixRun)
            .where(FixRun.analysis_id == analysis_id, FixRun.status.in_(ACTIVE))
            .values(**values)
        )


def current(analysis_id: UUID, queue: JobQueue) -> FixesOut | None:
    """None when nobody has looked for fixes yet."""
    with open_session() as session:
        if session.get(Analysis, analysis_id) is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "This analysis does not exist.")
        run = session.get(FixRun, analysis_id)
    if run and run.status in ACTIVE and queue.is_lost(analysis_id, "fixes"):
        change(analysis_id, status="failed", error=LOST_JOB)
        with open_session() as session:
            run = session.get(FixRun, analysis_id)
    return FixesOut.model_validate(run) if run else None


@router.get("")
def read_fixes(analysis_id: UUID, queue: QueueDep) -> FixesOut | None:
    return current(analysis_id, queue)


@router.post("", status_code=status.HTTP_202_ACCEPTED)
def look_for_fixes(analysis_id: UUID, queue: QueueDep) -> FixesOut | None:
    run = current(analysis_id, queue)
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
    return current(analysis_id, queue)


@router.get("/events", response_class=EventSourceResponse)
async def stream_fixes(
    first: Annotated[FixesOut | None, Depends(read_fixes)],
    analysis_id: UUID,
    queue: QueueDep,
    changes: Annotated[ChangeSource, Depends(get_changes)],
) -> AsyncIterable[FixesOut]:
    """Server-Sent Events: the whole run so far, after every step until it ends."""
    sent: FixesOut | None = None
    async for _ in changes(analysis_id):
        try:
            state = await run_in_threadpool(current, analysis_id, queue)
        except HTTPException:
            return  # Deleted.
        if state is None:
            return
        if state != sent:
            yield state
            sent = state
        if state.status not in ACTIVE:
            return
