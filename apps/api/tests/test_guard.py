import time
from collections.abc import Iterator

import pytest
from fakeredis import FakeRedis
from fastapi.testclient import TestClient
from pydantic import SecretStr, ValidationError
from redis.exceptions import ConnectionError as RedisDown
from sqlalchemy import Engine

from vod_api import guard, jobs
from vod_api.main import app
from vod_api.settings import Settings, get_settings

PASSWORD = "correct horse battery"  # noqa: S105
ID = "00000000-0000-4000-8000-000000000000"


@pytest.fixture
def redis(monkeypatch: pytest.MonkeyPatch) -> FakeRedis:
    fake = FakeRedis()
    monkeypatch.setattr(jobs, "get_redis", lambda: fake)
    monkeypatch.setattr(time, "time", lambda: 1_800_000_000)
    return fake


@pytest.fixture
def public(database: Engine, redis: FakeRedis, monkeypatch: pytest.MonkeyPatch) -> TestClient:
    """A copy with a password, as on a public address."""
    monkeypatch.setattr(get_settings(), "app_password", SecretStr(PASSWORD))
    return TestClient(app, base_url="https://testserver")


@pytest.fixture
def owner(public: TestClient) -> TestClient:
    assert public.post("/session", json={"password": PASSWORD}).status_code == 204
    return public


def every_route() -> Iterator[tuple[str, str]]:
    for path, methods in app.openapi()["paths"].items():
        for method in methods:
            yield method.upper(), path


def test_a_local_copy_needs_no_login(database: Engine) -> None:
    client = TestClient(app)
    assert client.get("/session").json() == {"login": False, "logged_in": True}
    assert client.get("/reels").status_code == 200


@pytest.mark.parametrize(
    ("method", "path"), [r for r in every_route() if r not in guard.PUBLIC], ids=" ".join
)
def test_every_other_route_is_closed_to_visitors(
    public: TestClient, method: str, path: str
) -> None:
    response = public.request(method, path.replace("{analysis_id}", ID))
    assert response.status_code == 401


def test_the_lists_name_routes_that_exist() -> None:
    routes = set(every_route())
    assert routes >= guard.PUBLIC
    assert routes >= guard.PER_HOUR.keys()


def test_visitors_see_the_scoreboard(public: TestClient) -> None:
    assert public.get("/scoreboard").status_code == 200
    assert public.get("/session").json() == {"login": True, "logged_in": False}


def test_logging_in_opens_the_app_and_logging_out_closes_it(owner: TestClient) -> None:
    assert owner.get("/session").json()["logged_in"] is True
    assert owner.get("/reels").status_code == 200
    token = owner.cookies[guard.COOKIE]
    assert owner.delete("/session").status_code == 204
    owner.cookies.set(guard.COOKIE, token)
    assert owner.get("/reels").status_code == 401  # The old cookie is worthless.


def test_the_cookie_is_hidden_from_scripts_and_other_sites(public: TestClient) -> None:
    header = public.post("/session", json={"password": PASSWORD}).headers["set-cookie"].lower()
    assert "httponly" in header
    assert "secure" in header
    assert "samesite=strict" in header


def test_the_password_and_the_token_are_not_stored(owner: TestClient, redis: FakeRedis) -> None:
    stored = str(redis.keys())
    assert owner.cookies[guard.COOKIE] not in stored
    assert PASSWORD not in stored


def test_a_new_password_ends_every_session(
    owner: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(get_settings(), "app_password", SecretStr("another long password"))
    assert owner.get("/reels").status_code == 401


def test_wrong_and_made_up_logins_fail(public: TestClient) -> None:
    assert public.post("/session", json={"password": "wrong"}).status_code == 403
    assert public.post("/session", json={"password": "pässwörd"}).status_code == 403
    public.cookies.set(guard.COOKIE, "made-up")
    assert public.get("/reels").status_code == 401


def test_guessing_the_password_is_stopped(public: TestClient) -> None:
    for _ in range(guard.LOGINS):
        assert public.post("/session", json={"password": "wrong"}).status_code == 403
    # Even the right password has to wait, or guessing could go on.
    refused = public.post("/session", json={"password": PASSWORD})
    assert refused.status_code == 429
    assert "Try again in" in refused.json()["detail"]
    assert int(refused.headers["retry-after"]) > 0


def test_heavy_work_is_limited_each_hour(
    owner: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    limit = guard.PER_HOUR[("POST", "/calibrations")]
    for _ in range(limit):
        assert owner.post("/calibrations").status_code == 409  # Not enough reels.
    assert owner.post("/calibrations").status_code == 429
    monkeypatch.setattr(time, "time", lambda: 1_800_000_000 + guard.HOUR)
    assert owner.post("/calibrations").status_code == 409


def test_public_pages_are_limited_each_minute(public: TestClient) -> None:
    for _ in range(guard.PUBLIC_PER_MINUTE):
        assert public.get("/scoreboard").status_code == 200
    assert public.get("/scoreboard").status_code == 429
    assert public.get("/health/live").status_code == 200


def test_nobody_gets_in_while_redis_is_down(
    public: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    def down() -> None:
        raise RedisDown

    monkeypatch.setattr(jobs, "get_redis", down)
    public.cookies.set(guard.COOKIE, "anything")
    assert public.get("/reels").status_code == 503


def test_a_short_password_is_refused() -> None:
    with pytest.raises(ValidationError, match="at least 12"):
        Settings(app_password=SecretStr("short"))
