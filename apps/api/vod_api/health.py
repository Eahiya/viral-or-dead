"""Real checks against each service. Nothing here is assumed to be up."""

import logging
import subprocess
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from typing import Literal

from pydantic import BaseModel
from rq import Worker
from sqlalchemy import text

from vod_api.db import get_engine
from vod_api.jobs import WORKER_TTL_SECONDS, get_redis

logger = logging.getLogger(__name__)

ServiceName = Literal["database", "queue", "worker", "ffmpeg"]
Check = Callable[[], str]


class CheckResult(BaseModel):
    name: ServiceName
    ok: bool
    detail: str
    duration_ms: float


class HealthReport(BaseModel):
    status: Literal["ok", "degraded"]
    checked_at: datetime
    checks: list[CheckResult]


class CheckFailed(Exception):
    """A failure whose message is safe to show in the browser."""


def check_database() -> str:
    with get_engine().connect() as connection:
        version = connection.execute(text("SHOW server_version")).scalar_one()
    return f"PostgreSQL {version}"


def check_queue() -> str:
    get_redis().ping()
    return "Redis answered"


def describe_worker(heartbeats: list[datetime], now: datetime) -> str:
    if not heartbeats:
        raise CheckFailed("No worker is registered")
    age = max(0, int((now - max(heartbeats)).total_seconds()))
    if age > WORKER_TTL_SECONDS * 2:
        raise CheckFailed(f"Last heartbeat was {age} s ago")
    return f"Last heartbeat {age} s ago"


def check_worker() -> str:
    beats = [w.last_heartbeat for w in Worker.all(connection=get_redis()) if w.last_heartbeat]
    aware = [b if b.tzinfo else b.replace(tzinfo=UTC) for b in beats]
    return describe_worker(aware, datetime.now(UTC))


def check_ffmpeg() -> str:
    result = subprocess.run(  # noqa: S603  fixed arguments, no shell
        ["ffmpeg", "-version"],  # noqa: S607
        capture_output=True,
        text=True,
        timeout=5,
        check=True,
    )
    return f"FFmpeg {result.stdout.split()[2]}"


CHECKS: dict[ServiceName, Check] = {
    "database": check_database,
    "queue": check_queue,
    "worker": check_worker,
    "ffmpeg": check_ffmpeg,
}


def run_check(name: ServiceName, check: Check) -> CheckResult:
    started = time.perf_counter()
    try:
        ok, detail = True, check()
    except CheckFailed as error:
        ok, detail = False, str(error)
    except Exception:
        # Driver errors can contain hostnames and credentials: log them, do not return them.
        logger.exception("Health check failed: %s", name)
        ok, detail = False, "Not reachable"
    duration_ms = round((time.perf_counter() - started) * 1000, 1)
    return CheckResult(name=name, ok=ok, detail=detail, duration_ms=duration_ms)


def get_checks() -> dict[ServiceName, Check]:
    return CHECKS


def run_checks(checks: dict[ServiceName, Check]) -> HealthReport:
    with ThreadPoolExecutor(max_workers=len(checks)) as pool:
        results = list(pool.map(run_check, checks.keys(), checks.values()))
    return HealthReport(
        status="ok" if all(r.ok for r in results) else "degraded",
        checked_at=datetime.now(UTC),
        checks=results,
    )
