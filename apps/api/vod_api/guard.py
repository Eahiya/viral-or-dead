"""The login and the rate limits of a public copy. Both are off without APP_PASSWORD."""

import hmac
import logging
import secrets
import time
from hashlib import sha256
from typing import Annotated

from fastapi import APIRouter, Cookie, HTTPException, Request, Response, status
from pydantic import BaseModel, Field
from redis.exceptions import RedisError

from vod_api import jobs
from vod_api.settings import get_settings

logger = logging.getLogger(__name__)

COOKIE = "vod_session"
SESSION_SECONDS = 30 * 24 * 3600
MINUTE, HOUR = 60, 3600

# Everything not listed here needs the login, so a new route starts out private.
PUBLIC = {
    ("GET", "/health/live"),
    ("GET", "/scoreboard"),
    ("GET", "/session"),
    ("POST", "/session"),
    ("DELETE", "/session"),
}
PUBLIC_PER_MINUTE = 120
LOGINS = 10
LOGIN_SECONDS = 15 * MINUTE
# Work that keeps the worker busy or, with an API key, costs money.
PER_HOUR = {
    ("POST", "/analyses"): 20,
    ("POST", "/analyses/{analysis_id}/retry"): 20,
    ("POST", "/analyses/{analysis_id}/fixes"): 20,
    ("POST", "/analyses/{analysis_id}/cut"): 20,
    ("POST", "/calibrations"): 20,
}

router = APIRouter()
SessionCookie = Annotated[str | None, Cookie(alias=COOKIE)]


class Login(BaseModel):
    password: str = Field(max_length=200)


class SessionOut(BaseModel):
    login: bool
    """This copy asks for a password."""
    logged_in: bool


def password() -> str:
    return get_settings().app_password.get_secret_value()


def session_key(token: str) -> str:
    # The password is part of the key, so changing it ends every session.
    return f"session:{hmac.new(password().encode(), token.encode(), sha256).hexdigest()}"


def unavailable(error: RedisError) -> HTTPException:
    logger.error("Redis is unreachable, so nobody can be let in: %s", type(error).__name__)
    return HTTPException(
        status.HTTP_503_SERVICE_UNAVAILABLE, "The login is not working right now. Try again soon."
    )


def is_logged_in(token: str | None) -> bool:
    if not password():
        return True
    if not token:
        return False
    try:
        return bool(jobs.get_redis().exists(session_key(token)))
    except RedisError as error:
        raise unavailable(error) from error


def count(name: str, limit: int, seconds: int) -> None:
    """Refuse once `name` has been counted more than `limit` times in this stretch of time."""
    now = int(time.time())
    key = f"limit:{name}:{now // seconds}"
    try:
        with jobs.get_redis().pipeline() as pipe:
            pipe.incr(key)
            pipe.expire(key, seconds)
            used = pipe.execute()[0]
    except RedisError as error:
        raise unavailable(error) from error
    if used > limit:
        wait = seconds - now % seconds
        minutes = -(-wait // MINUTE)
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS,
            f"Too many requests. Try again in {minutes} minute{'s' if minutes > 1 else ''}.",
            headers={"Retry-After": str(wait)},
        )


def visitor(request: Request) -> str:
    return request.client.host if request.client else "unknown"


def guard(request: Request, token: SessionCookie = None) -> None:
    """Runs before every route."""
    if not password():
        return
    route = (request.method, request.scope["route"].path)
    if route in PUBLIC:
        if route != ("GET", "/health/live"):
            count(f"public:{visitor(request)}", PUBLIC_PER_MINUTE, MINUTE)
        return
    if not is_logged_in(token):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Log in first.")
    if route in PER_HOUR:
        count(":".join(route), PER_HOUR[route], HOUR)


@router.get("/session")
def read_session(token: SessionCookie = None) -> SessionOut:
    return SessionOut(login=bool(password()), logged_in=is_logged_in(token))


@router.post("/session", status_code=status.HTTP_204_NO_CONTENT)
def log_in(given: Login, request: Request, response: Response) -> None:
    if not password():
        raise HTTPException(status.HTTP_409_CONFLICT, "This copy has no login.")
    count(f"login:{visitor(request)}", LOGINS, LOGIN_SECONDS)
    if not hmac.compare_digest(given.password.encode(), password().encode()):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "That password is not right.")
    token = secrets.token_urlsafe(32)
    try:
        jobs.get_redis().set(session_key(token), 1, ex=SESSION_SECONDS)
    except RedisError as error:
        raise unavailable(error) from error
    # Strict also stops other websites from acting with this login.
    response.set_cookie(
        COOKIE, token, max_age=SESSION_SECONDS, httponly=True, secure=True, samesite="strict"
    )


@router.delete("/session", status_code=status.HTTP_204_NO_CONTENT)
def log_out(response: Response, token: SessionCookie = None) -> None:
    if token:
        try:
            jobs.get_redis().delete(session_key(token))
        except RedisError as error:
            raise unavailable(error) from error
    response.delete_cookie(COOKIE, httponly=True, secure=True, samesite="strict")
