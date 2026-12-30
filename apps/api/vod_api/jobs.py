"""The job queue shared by the API (which enqueues) and the worker (which runs)."""

import logging
from functools import lru_cache
from typing import Protocol
from uuid import UUID

from redis import Redis
from redis.exceptions import RedisError
from rq import Queue
from rq.exceptions import NoSuchJobError
from rq.job import Job as RedisJob

from vod_api.models import Job
from vod_api.settings import get_settings

logger = logging.getLogger(__name__)

# Most urgent first. People wait for a cut or an upload, but can read while fixes are found.
QUEUES: tuple[Job, ...] = ("cut", "analysis", "fixes")
TASKS: dict[Job, str] = {
    "analysis": "vod_worker.tasks.analyse",
    "fixes": "vod_worker.tasks.look_for_fixes",
    "cut": "vod_worker.tasks.make_cut",
}
TIMEOUT_SECONDS: dict[Job, int] = {"analysis": 600, "fixes": 1200, "cut": 1200}
# An idle RQ worker refreshes its heartbeat a little more often than this.
WORKER_TTL_SECONDS = 30


class QueueUnavailable(Exception):
    pass


class JobQueue(Protocol):
    def enqueue(self, analysis_id: UUID, job: Job) -> None: ...

    def is_lost(self, analysis_id: UUID, job: Job) -> bool:
        """The job crashed or vanished, so it will never report back by itself."""


@lru_cache
def get_redis() -> Redis:
    return Redis.from_url(get_settings().redis_url, socket_connect_timeout=2)


def job_id(analysis_id: UUID, job: Job) -> str:
    return f"{job}-{analysis_id}"


class RedisQueue:
    def enqueue(self, analysis_id: UUID, job: Job) -> None:
        try:
            Queue(job, connection=get_redis()).enqueue(
                TASKS[job],
                str(analysis_id),
                job_id=job_id(analysis_id, job),
                job_timeout=TIMEOUT_SECONDS[job],
            )
        except RedisError as error:
            logger.exception("Could not enqueue a job")
            raise QueueUnavailable from error

    def is_lost(self, analysis_id: UUID, job: Job) -> bool:
        try:
            return RedisJob.fetch(job_id(analysis_id, job), connection=get_redis()).is_failed
        except NoSuchJobError:
            return True
        except RedisError:
            return False  # The queue is unreachable, which says nothing about the job.


def get_queue() -> JobQueue:
    return RedisQueue()
