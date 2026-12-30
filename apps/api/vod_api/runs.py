"""What the search for fixes and the new cut share: one stored run for each analysis."""

from collections.abc import AsyncIterator, Callable
from typing import Any, Protocol
from uuid import UUID

from fastapi import HTTPException, status
from fastapi.concurrency import run_in_threadpool
from sqlalchemy import update

from vod_api.db import open_session
from vod_api.events import ChangeSource
from vod_api.jobs import JobQueue, QueueUnavailable
from vod_api.models import ACTIVE, Analysis, CutRun, FixRun, Job, Status


class HasStatus(Protocol):
    status: Status


def change[Run: (FixRun, CutRun)](model: type[Run], analysis_id: UUID, **values: Any) -> None:
    """Change a run that is still active. The worker may have finished it since it was read."""
    with open_session() as session, session.begin():
        session.execute(
            update(model)
            .where(model.analysis_id == analysis_id, model.status.in_(ACTIVE))
            .values(**values)
        )


def start[Run: (FixRun, CutRun)](run: Run, job: Job, queue: JobQueue, not_started: str) -> None:
    """Replace any earlier run with this one and queue it."""
    with open_session() as session, session.begin():
        session.merge(run)
    try:
        queue.enqueue(run.analysis_id, job)
    except QueueUnavailable:
        change(type(run), run.analysis_id, status="failed", error=not_started)
        raise


def current[Run: (FixRun, CutRun)](
    model: type[Run], analysis_id: UUID, job: Job, queue: JobQueue, lost: str
) -> Run | None:
    """The stored run, after noticing a job that has crashed. None if there never was one."""
    with open_session() as session:
        if session.get(Analysis, analysis_id) is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "This analysis does not exist.")
        run = session.get(model, analysis_id)
    if run and run.status in ACTIVE and queue.is_lost(analysis_id, job):
        change(model, analysis_id, status="failed", error=lost)
        with open_session() as session:
            run = session.get(model, analysis_id)
    return run


async def follow[State: HasStatus](
    analysis_id: UUID, changes: ChangeSource, read: Callable[[], State | None]
) -> AsyncIterator[State]:
    """The state now, then after every change until the run ends."""
    sent: State | None = None
    async for _ in changes(analysis_id):
        try:
            state = await run_in_threadpool(read)
        except HTTPException:
            return  # Deleted.
        if state is None:
            return
        if state != sent:
            yield state
            sent = state
        if state.status not in ACTIVE:
            return
