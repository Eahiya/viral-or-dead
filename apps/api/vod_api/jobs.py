"""Names and connection shared by the API (which enqueues) and the worker (which runs)."""

from functools import lru_cache

from redis import Redis

from vod_api.settings import get_settings

QUEUE_NAME = "analysis"
# An idle RQ worker refreshes its heartbeat a little more often than this.
WORKER_TTL_SECONDS = 30


@lru_cache
def get_redis() -> Redis:
    return Redis.from_url(get_settings().redis_url, socket_connect_timeout=2)
