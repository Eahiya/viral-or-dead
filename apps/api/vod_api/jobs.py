"""The job queue shared by the API (which enqueues) and the worker (which runs)."""

import logging
from functools import lru_cache
from typing import Protocol
from uuid import UUID

from redis import Redis
from redis.exceptions import RedisError
from rq import Queue
from rq.exceptions import NoSuchJobError
from rq.job import Job

from vod_api.settings import get_settings

logger = logging.getLogger(__name__)

QUEUE_NAME = "analysis"
JOB_TIMEOUT_SECONDS = 600
# An idle RQ worker refreshes its heartbeat a little more often than this.
WORKER_TTL_SECONDS = 30


class QueueUnavailable(Exception):
    pass


class JobQueue(Protocol):
    def enqueue(self, analysis_id: UUID) -> None: ...

    def is_lost(self, analysis_id: UUID) -> bool:
        """The job crashed or vanished, so it will never report back by itself."""


@lru_cache
def get_redis() -> Redis:
    return Redis.from_url(get_settings().redis_url, socket_connect_timeout=2)


class RedisQueue:
    def enqueue(self, analysis_id: UUID) -> None:
        try:
            Queue(QUEUE_NAME, connection=get_redis()).enqueue(
                "vod_worker.tasks.analyse",
                str(analysis_id),
                job_id=str(analysis_id),
                job_timeout=JOB_TIMEOUT_SECONDS,
            )
        except RedisError as error:
            logger.exception("Could not enqueue a job")
            raise QueueUnavailable from error

    def is_lost(self, analysis_id: UUID) -> bool:
        try:
            return Job.fetch(str(analysis_id), connection=get_redis()).is_failed
        except NoSuchJobError:
            return True
        except RedisError:
            return False  # The queue is unreachable, which says nothing about the job.


def get_queue() -> JobQueue:
    return RedisQueue()
