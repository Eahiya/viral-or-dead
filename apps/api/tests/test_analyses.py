import json
from collections.abc import AsyncIterator, Iterator
from pathlib import Path
from uuid import UUID, uuid4

import httpx2
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine

from vod_api import routes
from vod_api.db import open_session
from vod_api.events import get_changes
from vod_api.jobs import QueueUnavailable, get_queue
from vod_api.main import app
from vod_api.models import Analysis, CutRun, FixRun, Job, StepResult
from vod_api.storage import LocalStorage


async def three_checks(analysis_id: UUID) -> AsyncIterator[None]:
    for _ in range(3):
        yield


class FakeQueue:
    def __init__(self) -> None:
        self.jobs: list[tuple[UUID, Job]] = []
        self.down = False
        self.lost = False

    def enqueue(self, analysis_id: UUID, job: Job) -> None:
        if self.down:
            raise QueueUnavailable
        self.jobs.append((analysis_id, job))

    def is_lost(self, analysis_id: UUID, job: Job) -> bool:
        return self.lost


@pytest.fixture
def queue() -> FakeQueue:
    return FakeQueue()


@pytest.fixture
def client(database: Engine, storage: LocalStorage, queue: FakeQueue) -> Iterator[TestClient]:
    app.dependency_overrides[get_queue] = lambda: queue
    app.dependency_overrides[get_changes] = lambda: three_checks
    yield TestClient(app)
    app.dependency_overrides.clear()


def upload(client: TestClient, path: Path, name: str = "my reel.mp4") -> httpx2.Response:
    response: httpx2.Response = client.post(
        "/analyses",
        params={"filename": name},
        content=path.read_bytes(),
        headers={"Content-Type": "application/octet-stream"},
    )
    return response


def stored_files(storage: LocalStorage) -> list[Path]:
    return [p for p in storage.root.rglob("*") if p.is_file()]


def test_upload_stores_the_video_and_queues_a_job(
    client: TestClient, storage: LocalStorage, queue: FakeQueue, still_then_busy: Path
) -> None:
    response = upload(client, still_then_busy)
    assert response.status_code == 201
    body = response.json()
    assert body["status"] == "queued"
    assert body["filename"] == "my reel.mp4"
    assert body["video"]["is_vertical"] is True
    assert body["prediction"] is None
    assert queue.jobs == [(UUID(body["id"]), "analysis")]
    # The name the person chose never becomes a path.
    [stored] = stored_files(storage)
    assert "reel" not in str(stored.relative_to(storage.root))
    assert client.get(f"/analyses/{body['id']}").json() == body


def test_a_hostile_filename_is_only_text(
    client: TestClient, storage: LocalStorage, still_then_busy: Path
) -> None:
    response = upload(client, still_then_busy, "../../etc/passwd\x00" + "a" * 500)
    assert response.status_code == 201
    name = response.json()["filename"]
    assert "\x00" not in name
    assert len(name) <= 200
    assert len(stored_files(storage)) == 1


def test_invalid_content_is_rejected_and_not_kept(
    client: TestClient, storage: LocalStorage, queue: FakeQueue, webm: Path, too_long: Path
) -> None:
    for path in (webm, too_long):
        response = upload(client, path)
        assert response.status_code == 422
        assert "Upload" in response.json()["detail"] or "MP4" in response.json()["detail"]
    assert queue.jobs == []
    assert stored_files(storage) == []


def test_size_limit_holds_with_and_without_a_declared_length(
    client: TestClient, storage: LocalStorage, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(routes, "MAX_UPLOAD_BYTES", 1000)
    headers = {"Content-Type": "application/octet-stream"}
    chunks = (b"x" * 400 for _ in range(5))
    for content in (b"x" * 1001, chunks):
        response = client.post(
            "/analyses", params={"filename": "a.mp4"}, content=content, headers=headers
        )
        assert response.status_code == 413
    assert stored_files(storage) == []


def test_other_websites_cannot_post_without_a_preflight(client: TestClient) -> None:
    response = client.post(
        "/analyses",
        params={"filename": "a.mp4"},
        content=b"x",
        headers={"Content-Type": "text/plain"},
    )
    assert response.status_code == 415


def test_queue_failure_leaves_nothing_behind(
    client: TestClient, storage: LocalStorage, queue: FakeQueue, still_then_busy: Path
) -> None:
    queue.down = True
    assert upload(client, still_then_busy).status_code == 503
    assert stored_files(storage) == []
    with open_session() as session:
        assert session.query(Analysis).count() == 0


def test_video_supports_seeking(client: TestClient, still_then_busy: Path) -> None:
    analysis_id = upload(client, still_then_busy).json()["id"]
    response = client.get(f"/analyses/{analysis_id}/video", headers={"Range": "bytes=0-99"})
    assert response.status_code == 206
    assert response.content == still_then_busy.read_bytes()[:100]
    assert response.headers["content-type"] == "video/mp4"
    assert response.headers["x-content-type-options"] == "nosniff"


def test_delete_removes_the_row_and_every_file(
    client: TestClient, storage: LocalStorage, still_then_busy: Path
) -> None:
    analysis_id = upload(client, still_then_busy).json()["id"]
    assert client.delete(f"/analyses/{analysis_id}").status_code == 204
    assert stored_files(storage) == []
    assert client.get(f"/analyses/{analysis_id}").status_code == 404
    assert client.get(f"/analyses/{analysis_id}/video").status_code == 404


def test_a_crashed_job_is_reported_as_failed(
    client: TestClient, queue: FakeQueue, still_then_busy: Path
) -> None:
    analysis_id = upload(client, still_then_busy).json()["id"]
    queue.lost = True
    body = client.get(f"/analyses/{analysis_id}").json()
    assert body["status"] == "failed"
    assert body["error"]


def test_a_finished_analysis_is_never_marked_lost(
    client: TestClient, queue: FakeQueue, still_then_busy: Path
) -> None:
    analysis_id = upload(client, still_then_busy).json()["id"]
    with open_session() as session, session.begin():
        row = session.get(Analysis, UUID(analysis_id))
        assert row is not None
        row.status = "done"
    queue.lost = True
    assert client.get(f"/analyses/{analysis_id}").json()["status"] == "done"


def set_row(analysis_id: str, **values: object) -> None:
    with open_session() as session, session.begin():
        row = session.get(Analysis, UUID(analysis_id))
        assert row is not None
        for name, value in values.items():
            setattr(row, name, value)


def events(client: TestClient, analysis_id: str) -> list[dict[str, object]]:
    response = client.get(f"/analyses/{analysis_id}/events")
    assert response.headers["content-type"].startswith("text/event-stream")
    lines = response.text.splitlines()
    return [json.loads(line.removeprefix("data: ")) for line in lines if line.startswith("data: ")]


def test_events_send_the_state_once_per_change(client: TestClient, still_then_busy: Path) -> None:
    analysis_id = upload(client, still_then_busy).json()["id"]
    set_row(analysis_id, status="running", stage="text", progress=0.4)
    assert events(client, analysis_id) == [
        {"status": "running", "stage": "text", "progress": 0.4, "error": None}
    ]


def test_events_stop_when_the_analysis_ends(
    client: TestClient, queue: FakeQueue, still_then_busy: Path
) -> None:
    async def finish_then_change(analysis_id: UUID) -> AsyncIterator[None]:
        yield
        set_row(str(analysis_id), status="done")
        yield
        raise AssertionError("The stream should have ended")

    app.dependency_overrides[get_changes] = lambda: finish_then_change
    analysis_id = upload(client, still_then_busy).json()["id"]
    assert [e["status"] for e in events(client, analysis_id)] == ["queued", "done"]


def test_events_report_a_crashed_job(
    client: TestClient, queue: FakeQueue, still_then_busy: Path
) -> None:
    analysis_id = upload(client, still_then_busy).json()["id"]
    queue.lost = True
    assert [e["status"] for e in events(client, analysis_id)] == ["failed"]


def test_only_a_failed_analysis_can_run_again(
    client: TestClient, queue: FakeQueue, still_then_busy: Path
) -> None:
    analysis_id = upload(client, still_then_busy).json()["id"]
    assert client.post(f"/analyses/{analysis_id}/retry").status_code == 409
    set_row(analysis_id, status="failed", error="Broken")
    body = client.post(f"/analyses/{analysis_id}/retry").json()
    assert (body["status"], body["error"]) == ("queued", None)
    assert queue.jobs == [(UUID(analysis_id), "analysis")] * 2


def test_retry_without_a_queue_stays_failed(
    client: TestClient, queue: FakeQueue, still_then_busy: Path
) -> None:
    analysis_id = upload(client, still_then_busy).json()["id"]
    set_row(analysis_id, status="failed", error="Broken")
    queue.down = True
    assert client.post(f"/analyses/{analysis_id}/retry").status_code == 503
    body = client.get(f"/analyses/{analysis_id}").json()
    assert (body["status"], body["error"]) == ("failed", "Broken")


def test_content_and_its_removal(client: TestClient, still_then_busy: Path) -> None:
    analysis_id = upload(client, still_then_busy).json()["id"]
    assert client.get(f"/analyses/{analysis_id}/content").json() == {
        "cuts": [],
        "speech": None,
        "text": None,
    }
    words = {"language": "en", "words": [{"start": 0, "end": 1, "text": "hi"}]}
    with open_session() as session, session.begin():
        session.add(
            StepResult(
                analysis_id=UUID(analysis_id), step="speech", version="1", data={"result": words}
            )
        )
        session.add(
            StepResult(
                analysis_id=UUID(analysis_id),
                step="visuals",
                version="1",
                data={"result": {"cuts": [1.5]}},
            )
        )
    content = client.get(f"/analyses/{analysis_id}/content").json()
    assert (content["cuts"], content["speech"]) == ([1.5], words)
    client.delete(f"/analyses/{analysis_id}")
    with open_session() as session:
        assert session.query(StepResult).count() == 0


def finished(client: TestClient, video: Path) -> str:
    analysis_id: str = upload(client, video).json()["id"]
    set_row(analysis_id, status="done")
    return analysis_id


def set_run(analysis_id: str, **values: object) -> None:
    with open_session() as session, session.begin():
        run = session.get(FixRun, UUID(analysis_id))
        assert run is not None
        for name, value in values.items():
            setattr(run, name, value)


def test_fixes_wait_for_the_analysis(
    client: TestClient, queue: FakeQueue, still_then_busy: Path
) -> None:
    analysis_id = upload(client, still_then_busy).json()["id"]
    assert client.get(f"/analyses/{analysis_id}/fixes").json() is None
    assert client.post(f"/analyses/{analysis_id}/fixes").status_code == 409
    assert (UUID(analysis_id), "fixes") not in queue.jobs


def test_fixes_can_be_started_once_at_a_time_and_run_again(
    client: TestClient, queue: FakeQueue, still_then_busy: Path
) -> None:
    analysis_id = finished(client, still_then_busy)
    response = client.post(f"/analyses/{analysis_id}/fixes")
    assert response.status_code == 202
    queued: dict[str, object] = {"status": "queued", "error": None, "steps": [], "report": None}
    assert response.json() == queued
    assert queue.jobs[-1] == (UUID(analysis_id), "fixes")
    assert client.post(f"/analyses/{analysis_id}/fixes").status_code == 409

    set_run(analysis_id, status="failed", error="Broken")
    assert client.post(f"/analyses/{analysis_id}/fixes").json() == queued


def test_a_lost_or_unqueued_search_is_reported_as_failed(
    client: TestClient, queue: FakeQueue, still_then_busy: Path
) -> None:
    analysis_id = finished(client, still_then_busy)
    queue.down = True
    assert client.post(f"/analyses/{analysis_id}/fixes").status_code == 503
    assert client.get(f"/analyses/{analysis_id}/fixes").json()["status"] == "failed"

    queue.down = False
    client.post(f"/analyses/{analysis_id}/fixes")
    queue.lost = True
    body = client.get(f"/analyses/{analysis_id}/fixes").json()
    assert body["status"] == "failed" and body["error"]


def test_fix_events_show_each_step_until_the_end(client: TestClient, still_then_busy: Path) -> None:
    analysis_id = finished(client, still_then_busy)
    client.post(f"/analyses/{analysis_id}/fixes")
    step: dict[str, object] = {
        "tool": "get_transcript",
        "action": "Read",
        "input": {},
        "finding": None,
        "ok": True,
    }

    async def work(_: UUID) -> AsyncIterator[None]:
        yield
        set_run(analysis_id, status="running", steps=[step])
        yield
        set_run(analysis_id, status="failed", error="Broken")
        yield
        raise AssertionError("The stream should have ended")

    app.dependency_overrides[get_changes] = lambda: work
    response = client.get(f"/analyses/{analysis_id}/fixes/events")
    lines = [line for line in response.text.splitlines() if line.startswith("data: ")]
    seen = [json.loads(line.removeprefix("data: ")) for line in lines]
    assert [(s["status"], len(s["steps"])) for s in seen] == [
        ("queued", 0),
        ("running", 1),
        ("failed", 1),
    ]


def test_deleting_removes_the_fixes(client: TestClient, still_then_busy: Path) -> None:
    analysis_id = finished(client, still_then_busy)
    client.post(f"/analyses/{analysis_id}/fixes")
    client.delete(f"/analyses/{analysis_id}")
    with open_session() as session:
        assert session.query(FixRun).count() == 0


TESTED: dict[str, object] = {
    "source": "Rule-based",
    "fixes": [],
    "before": 0.4,
    "combined": {
        "operations": [{"kind": "remove", "start": 0, "end": 2}],
        "duration": 4,
        "score": 0.6,
        "average_watch": 2.4,
        "from_length": 0.01,
        "gain": 0.19,
    },
}


def with_fixes(client: TestClient, video: Path, report: dict[str, object] = TESTED) -> str:
    analysis_id = finished(client, video)
    client.post(f"/analyses/{analysis_id}/fixes")
    set_run(analysis_id, status="done", report=report)
    return analysis_id


def set_cut(analysis_id: str, **values: object) -> None:
    with open_session() as session, session.begin():
        run = session.get(CutRun, UUID(analysis_id))
        assert run is not None
        for name, value in values.items():
            setattr(run, name, value)


def test_a_cut_needs_a_tested_edit(client: TestClient, still_then_busy: Path) -> None:
    analysis_id = finished(client, still_then_busy)
    assert client.get(f"/analyses/{analysis_id}/cut").json() is None
    assert client.post(f"/analyses/{analysis_id}/cut").status_code == 409
    analysis_id = with_fixes(client, still_then_busy, {**TESTED, "combined": None})
    assert client.post(f"/analyses/{analysis_id}/cut").status_code == 409


def test_a_cut_is_made_once_and_again_only_after_a_failure(
    client: TestClient, queue: FakeQueue, still_then_busy: Path
) -> None:
    analysis_id = with_fixes(client, still_then_busy)
    job: tuple[UUID, Job] = (UUID(analysis_id), "cut")
    for _ in range(2):
        response = client.post(f"/analyses/{analysis_id}/cut")
        assert (response.status_code, response.json()["status"]) == (202, "queued")
    assert queue.jobs.count(job) == 1

    queue.lost = True
    body = client.get(f"/analyses/{analysis_id}/cut").json()
    assert body["status"] == "failed" and body["error"]
    queue.lost = False
    assert client.post(f"/analyses/{analysis_id}/cut").json()["error"] is None
    assert queue.jobs.count(job) == 2

    set_cut(analysis_id, status="failed")
    queue.down = True
    assert client.post(f"/analyses/{analysis_id}/cut").status_code == 503
    assert client.get(f"/analyses/{analysis_id}/cut").json()["status"] == "failed"


def test_the_new_cut_can_be_watched_and_saved(
    client: TestClient, storage: LocalStorage, still_then_busy: Path, tmp_path: Path
) -> None:
    analysis_id = with_fixes(client, still_then_busy)
    client.post(f"/analyses/{analysis_id}/cut")
    address = f"/analyses/{analysis_id}/cut/video"
    made = tmp_path / "made.mp4"
    made.write_bytes(b"0123456789")
    storage.put(f"{analysis_id}/cut.mp4", made)
    # Not before it is finished.
    assert client.get(address).status_code == 404
    set_cut(analysis_id, status="done")
    part = client.get(address, headers={"Range": "bytes=2-4"})
    assert (part.status_code, part.content) == (206, b"234")
    assert part.headers["content-disposition"].startswith("inline")
    saved = client.get(address, params={"save": "true"})
    assert saved.headers["content-disposition"].startswith("attachment")
    assert "my%20reel%20new%20cut.mp4" in saved.headers["content-disposition"]

    client.delete(f"/analyses/{analysis_id}")
    assert stored_files(storage) == []
    with open_session() as session:
        assert session.query(CutRun).count() == 0


def test_a_hostile_name_cannot_add_headers(
    client: TestClient, storage: LocalStorage, still_then_busy: Path, tmp_path: Path
) -> None:
    analysis_id = with_fixes(client, still_then_busy)
    client.post(f"/analyses/{analysis_id}/cut")
    made = tmp_path / "made.mp4"
    made.write_bytes(b"0")
    storage.put(f"{analysis_id}/cut.mp4", made)
    set_cut(analysis_id, status="done")
    set_row(analysis_id, filename='../a"; filename="evil.exe\\\r\nX-Bad: 1.mp4')
    headers = client.get(f"/analyses/{analysis_id}/cut/video?save=true").headers
    assert "x-bad" not in headers
    assert "evil.exe" not in headers["content-disposition"].replace("%22", "").split("'")[0]


def test_looking_for_fixes_again_drops_the_old_cut(
    client: TestClient, still_then_busy: Path
) -> None:
    analysis_id = with_fixes(client, still_then_busy)
    client.post(f"/analyses/{analysis_id}/cut")
    client.post(f"/analyses/{analysis_id}/fixes")
    assert client.get(f"/analyses/{analysis_id}/cut").json() is None


def test_cut_events_end_with_the_cut(client: TestClient, still_then_busy: Path) -> None:
    analysis_id = with_fixes(client, still_then_busy)
    client.post(f"/analyses/{analysis_id}/cut")
    set_cut(analysis_id, status="failed", error="Broken")
    text = client.get(f"/analyses/{analysis_id}/cut/events").text
    assert text.count("data: ") == 1 and "Broken" in text


def test_unknown_analysis_is_404(client: TestClient) -> None:
    for response in (
        client.get(f"/analyses/{uuid4()}/events"),
        client.get(f"/analyses/{uuid4()}/content"),
        client.post(f"/analyses/{uuid4()}/retry"),
        client.get(f"/analyses/{uuid4()}"),
        client.get(f"/analyses/{uuid4()}/video"),
        client.get(f"/analyses/{uuid4()}/fixes"),
        client.get(f"/analyses/{uuid4()}/fixes/events"),
        client.post(f"/analyses/{uuid4()}/fixes"),
        client.get(f"/analyses/{uuid4()}/cut"),
        client.get(f"/analyses/{uuid4()}/cut/events"),
        client.get(f"/analyses/{uuid4()}/cut/video"),
        client.post(f"/analyses/{uuid4()}/cut"),
        client.delete(f"/analyses/{uuid4()}"),
    ):
        assert response.status_code == 404
