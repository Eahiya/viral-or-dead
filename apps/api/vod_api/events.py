"""Tells open report pages that an analysis has changed.

The message carries no data: the database is the only source of truth, so a lost message can delay
an update but never show something false.
"""

import asyncio
import logging
from collections.abc import AsyncIterator, Callable
from uuid import UUID

from redis import Redis
from redis import asyncio as aioredis
from redis.exceptions import RedisError

from vod_api.settings import get_settings

logger = logging.getLogger(__name__)

# Look at the database this often even without a message. This is how a crashed job is noticed.
RECHECK_SECONDS = 3.0

ChangeSource = Callable[[UUID], AsyncIterator[None]]


def channel(analysis_id: UUID) -> str:
    return f"analysis:{analysis_id}"


def announce(redis: Redis, analysis_id: UUID) -> None:
    try:
        redis.publish(channel(analysis_id), "changed")
    except RedisError:
        logger.warning("Could not announce a change; pages will notice it a little later")


async def changes(analysis_id: UUID) -> AsyncIterator[None]:
    """Yields once at the start, then after every change and at least every few seconds."""
    client = aioredis.Redis.from_url(get_settings().redis_url, socket_connect_timeout=2)
    try:
        async with client.pubsub() as pubsub:
            try:
                await pubsub.subscribe(channel(analysis_id))
                while True:
                    yield
                    await pubsub.get_message(
                        ignore_subscribe_messages=True, timeout=RECHECK_SECONDS
                    )
            except RedisError:
                logger.warning("Redis is unreachable; checking the database on a timer instead")
        while True:
            yield
            await asyncio.sleep(RECHECK_SECONDS)
    finally:
        await client.aclose()


def get_changes() -> ChangeSource:
    return changes
