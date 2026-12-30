from collections.abc import Iterator
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from vod_api.health import Check, CheckFailed, describe_worker, get_checks
from vod_api.main import app

NOW = datetime(2026, 1, 1, tzinfo=UTC)


@pytest.fixture
def client() -> Iterator[TestClient]:
    yield TestClient(app)
    app.dependency_overrides.clear()


def fail_with(error: Exception) -> Check:
    def check() -> str:
        raise error

    return check


def test_live_does_not_touch_other_services(client: TestClient) -> None:
    app.dependency_overrides[get_checks] = lambda: {"database": fail_with(RuntimeError())}
    assert client.get("/health/live").status_code == 200


def test_all_services_up(client: TestClient) -> None:
    app.dependency_overrides[get_checks] = lambda: {
        "database": lambda: "PostgreSQL 18",
        "queue": lambda: "Redis answered",
    }
    response = client.get("/health")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert [c["name"] for c in body["checks"]] == ["database", "queue"]


def test_one_failure_degrades_but_still_reports_the_rest(client: TestClient) -> None:
    app.dependency_overrides[get_checks] = lambda: {
        "database": lambda: "PostgreSQL 18",
        "worker": fail_with(CheckFailed("No worker is registered")),
    }
    response = client.get("/health")
    assert response.status_code == 503
    body = response.json()
    assert body["status"] == "degraded"
    assert [c["ok"] for c in body["checks"]] == [True, False]
    assert body["checks"][1]["detail"] == "No worker is registered"


def test_unexpected_errors_do_not_leak_secrets(client: TestClient) -> None:
    app.dependency_overrides[get_checks] = lambda: {
        "database": fail_with(RuntimeError("postgresql://vod:hunter2@db refused"))
    }
    response = client.get("/health")
    assert "hunter2" not in response.text
    assert response.json()["checks"][0]["detail"] == "Not reachable"


def test_cors_allows_only_the_web_app(client: TestClient) -> None:
    allowed = client.get("/health/live", headers={"Origin": "http://localhost:3000"})
    other = client.get("/health/live", headers={"Origin": "http://evil.example"})
    assert allowed.headers["access-control-allow-origin"] == "http://localhost:3000"
    assert "access-control-allow-origin" not in other.headers


def test_worker_uses_the_newest_heartbeat() -> None:
    beats = [NOW - timedelta(hours=1), NOW - timedelta(seconds=4)]
    assert describe_worker(beats, NOW) == "Last heartbeat 4 s ago"


@pytest.mark.parametrize("beats", [[], [NOW - timedelta(minutes=5)]])
def test_missing_or_stale_worker_fails(beats: list[datetime]) -> None:
    with pytest.raises(CheckFailed):
        describe_worker(beats, NOW)
