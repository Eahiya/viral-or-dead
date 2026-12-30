"""Real results, locked predictions, the scoreboard and calibration."""

import csv
import io
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import httpx2
import pytest
from fastapi.testclient import TestClient
from model_cases import FAST_CUTS, LIVELY, STILL, build, steady
from sqlalchemy import Engine

from vod_api import scoreboard
from vod_api.db import open_session
from vod_api.main import app
from vod_api.models import Analysis, CalibrationRun, LockedPrediction, RealResults
from vod_api.storage import LocalStorage
from vod_model import Calibration, Evaluation, predict

HARSH = Calibration(version=1, reels=1, base=2, opening=2, signals=1.5)
VIDEO = {
    "duration": 20.0,
    "width": 1080,
    "height": 1920,
    "has_audio": True,
}


@pytest.fixture
def client(database: Engine, storage: LocalStorage) -> Iterator[TestClient]:
    yield TestClient(app)


def add(name: str = "reel.mp4", still_from: int = 10, analysed: bool = True, age: int = 0) -> UUID:
    motion = [LIVELY] * still_from + [STILL] * (20 - still_from)
    features = build(20, [c for c in FAST_CUTS if c < still_from], motion, steady(20))
    row = Analysis(
        id=uuid4(),
        created_at=datetime.now(UTC) - timedelta(minutes=age),
        filename=name,
        video=VIDEO,
        status="done" if analysed else "running",
        features=features.model_dump() if analysed else None,
        prediction=predict(features).model_dump() if analysed else None,
    )
    with open_session() as session, session.begin():
        session.add(row)
        return row.id


def put(client: TestClient, video: UUID, **insights: object) -> httpx2.Response:
    response: httpx2.Response = client.put(f"/analyses/{video}/insights", json=insights)
    return response


def send_csv(client: TestClient, text: str | bytes) -> httpx2.Response:
    content = text.encode() if isinstance(text, str) else text
    response: httpx2.Response = client.post(
        "/reels/import", content=content, headers={"Content-Type": "text/csv"}
    )
    return response


# ---- Results ----


def test_the_list_holds_every_video_newest_first(client: TestClient) -> None:
    old, new = add("old.mp4", age=5), add("new.mp4", analysed=False)
    put(client, old, average_watch=8.5)
    first, second = client.get("/reels").json()
    assert (first["id"], first["status"], first["score"]) == (str(new), "running", None)
    assert (second["id"], second["source"]) == (str(old), "Heuristic estimate")
    assert second["insights"]["average_watch"] == 8.5
    assert second["duration"] == 20


def test_results_can_be_saved_and_corrected(client: TestClient) -> None:
    video = add()
    points = [{"time": 0, "share": 1}, {"time": 3, "share": 0.6}]
    assert put(client, video, skip_rate=0.4, retention=points).status_code == 200
    assert put(client, video, average_watch=9).status_code == 200
    (reel,) = client.get("/reels").json()
    # The new entry replaces the old one completely.
    assert reel["insights"]["average_watch"] == 9
    assert reel["insights"]["skip_rate"] is None and reel["insights"]["retention"] is None


def test_wrong_results_are_refused(client: TestClient) -> None:
    video = add()
    assert put(client, video).status_code == 422
    assert put(client, video, skip_rate=40).status_code == 422
    late = put(client, video, skip_rate=0.4, skip_second=25)
    assert late.status_code == 422 and "before 20.0 s" in late.json()["detail"]
    assert put(client, uuid4(), average_watch=3).status_code == 404
    assert put(client, add(analysed=False), average_watch=3).status_code == 422


# ---- Locking ----


def test_a_prediction_is_locked_once_and_before_the_results(client: TestClient) -> None:
    video = add()
    address = f"/analyses/{video}/lock"
    assert client.get(address).json() == {"locked_at": None, "has_results": False}
    assert client.post(address).status_code == 201
    locked_at = client.get(address).json()["locked_at"]
    assert client.post(address).status_code == 409
    assert client.get(address).json()["locked_at"] == locked_at

    known = add()
    put(client, known, average_watch=9)
    refused = client.post(f"/analyses/{known}/lock")
    assert refused.status_code == 409 and "already entered" in refused.json()["detail"]
    assert client.post(f"/analyses/{add(analysed=False)}/lock").status_code == 409
    assert client.post(f"/analyses/{uuid4()}/lock").status_code == 404
    assert client.get(f"/analyses/{uuid4()}/lock").status_code == 404


def test_a_locked_prediction_cannot_be_changed_or_removed(client: TestClient) -> None:
    video = add()
    address = f"/analyses/{video}/lock"
    client.post(address)
    before = client.get("/scoreboard").json()["entries"]
    for method in ("PUT", "PATCH", "DELETE"):
        assert client.request(method, address, json={}).status_code == 405
    with open_session() as session, session.begin():
        row = session.get(Analysis, video)
        assert row is not None
        row.filename, row.prediction = "renamed.mp4", None
    assert client.get("/scoreboard").json()["entries"] == before


def test_deleting_the_video_does_not_hide_a_miss(
    client: TestClient,
) -> None:
    locked, unlocked = add("locked.mp4"), add("other.mp4")
    client.post(f"/analyses/{locked}/lock")
    for video in (locked, unlocked):
        put(client, video, average_watch=0.5)
        assert client.delete(f"/analyses/{video}").status_code == 204
    (entry,) = client.get("/scoreboard").json()["entries"]
    assert (entry["title"], entry["video_deleted"]) == ("locked.mp4", True)
    assert entry["outcome"]["inside"] is False
    with open_session() as session:
        assert session.query(RealResults).count() == 1
        assert session.query(LockedPrediction).count() == 1


def test_the_scoreboard_shows_every_lock_with_or_without_results(client: TestClient) -> None:
    waiting, hit = add("waiting.mp4"), add("hit.mp4")
    for video in (waiting, hit):
        client.post(f"/analyses/{video}/lock")
    add("never locked.mp4")
    with open_session() as session:
        row = session.get(Analysis, hit)
        assert row is not None and row.prediction is not None
        predicted = row.prediction["average_watch"]
    put(client, hit, average_watch=predicted, skip_rate=0.3)
    board = client.get("/scoreboard").json()
    assert [e["title"] for e in board["entries"]] == ["hit.mp4", "waiting.mp4"]
    assert board["entries"][0]["outcome"]["inside"] is True
    assert board["entries"][0]["results_at"] is not None
    assert board["entries"][1]["outcome"] is None
    assert (board["reels_with_results"], board["latest"]) == (1, None)


# ---- CSV ----


def test_a_downloaded_file_can_be_filled_in_and_imported(client: TestClient) -> None:
    video, other = add("one, two.mp4"), add("two.mp4")
    add("unfinished.mp4", analysed=False)
    response = client.get("/reels.csv")
    assert response.headers["content-type"].startswith("text/csv")
    rows = list(csv.DictReader(io.StringIO(response.text)))
    assert {r["id"] for r in rows} == {str(video), str(other)}
    row = next(r for r in rows if r["id"] == str(video))
    row |= {
        "average_watch_seconds": "9.5",
        "skip_rate_percent": "42%",
        "skip_second": "3",
        "retention_percent": "0:100 3:58 20:12.5",
    }
    target = io.StringIO()
    writer = csv.DictWriter(target, fieldnames=list(row))
    writer.writeheader()
    writer.writerows(rows)
    # As a spreadsheet would save it, with a mark at the start.
    assert send_csv(client, b"\xef\xbb\xbf" + target.getvalue().encode()).json() == {"imported": 1}

    reels = {r["id"]: r["insights"] for r in client.get("/reels").json()}
    assert reels[str(other)] is None
    assert reels[str(video)] == {
        "average_watch": 9.5,
        "skip_rate": 0.42,
        "skip_second": 3.0,
        "retention": [
            {"time": 0.0, "share": 1.0},
            {"time": 3.0, "share": 0.58},
            {"time": 20.0, "share": 0.125},
        ],
    }
    # Exporting and importing again changes nothing.
    again = client.get("/reels.csv").text
    assert "0:100 3:58 20:12.5" in again
    assert send_csv(client, again).json() == {"imported": 1}
    assert {r["id"]: r["insights"] for r in client.get("/reels").json()} == reels


def test_a_file_name_is_enough_when_it_is_unique(client: TestClient) -> None:
    add("one.mp4")
    good = "Filename,Average_watch_seconds\none.mp4,7\n"
    assert send_csv(client, good).json() == {"imported": 1}
    add("one.mp4")
    assert "2 videos have this filename" in send_csv(client, good).json()["detail"][0]


def test_an_import_is_all_or_nothing_and_names_every_problem(client: TestClient) -> None:
    video = add("one.mp4")
    lines = [
        "id,filename,average_watch_seconds,skip_rate_percent,retention_percent",
        f"{video},,7,,",
        f"{video},,8,,",
        ",gone.mp4,7,,",
        "not-an-id,,7,,",
        f"{uuid4()},,7,,",
        f"{video},,seven,,",
        f"{video},,,140,",
        f"{video},,,,3-50",
        f"{video},,nan,,",
        f"{video},,,,30:10",
    ]
    response = send_csv(client, "\n".join(lines))
    assert response.status_code == 422
    problems = response.json()["detail"]
    assert [p.partition(":")[0] for p in problems] == [f"Line {n}" for n in range(3, 12)]
    assert "twice" in problems[0] and "No video has this filename" in problems[1]
    assert "from 0 to 100" in problems[5]
    assert client.get("/reels").json()[0]["insights"] is None


@pytest.mark.parametrize("text", ["", "a,b\n1,2\n", "id,average_watch_seconds\n", b"\xff\xfe\x00"])
def test_other_files_are_refused(client: TestClient, text: str | bytes) -> None:
    assert send_csv(client, text).status_code == 422


def test_other_types_and_huge_files_are_refused(client: TestClient) -> None:
    assert client.post("/reels/import", content="id").status_code == 415
    assert send_csv(client, "x" * (1024 * 1024 + 1)).status_code == 413


def test_a_file_name_cannot_become_a_formula(client: TestClient) -> None:
    add('=HYPERLINK("http://evil.example").mp4')
    rows = list(csv.reader(io.StringIO(client.get("/reels.csv").text)))
    assert rows[1][1].startswith("'=")


# ---- Calibration ----


def with_results(client: TestClient, count: int, truth: Calibration) -> None:
    for i in range(count):
        video = add(f"{i}.mp4", still_from=4 + i)
        with open_session() as session:
            row = session.get(Analysis, video)
            assert row is not None
            features = build(
                20,
                [c for c in FAST_CUTS if c < 4 + i],
                [LIVELY] * (4 + i) + [STILL] * (16 - i),
                steady(20),
            )
        put(client, video, average_watch=predict(features, truth).average_watch)


def test_calibration_needs_enough_reels(client: TestClient) -> None:
    with_results(client, scoreboard.MIN_REELS - 1, HARSH)
    response = client.post("/calibrations")
    assert response.status_code == 409 and "There are 9" in response.json()["detail"]
    assert scoreboard.current_calibration() is None


def test_a_calibration_that_helps_is_used(client: TestClient) -> None:
    with_results(client, 12, HARSH)
    made = client.post("/calibrations")
    assert made.status_code == 201
    result = made.json()
    assert result["in_use"] and result["evaluation"]["reels"] == 12
    assert result["calibration"]["version"] == 1 and result["calibration"]["base"] > 1.1
    current = scoreboard.current_calibration()
    assert current is not None and current.version == 1
    assert client.get("/scoreboard").json()["latest"]["calibration"] == result["calibration"]
    assert client.post("/calibrations").json()["calibration"]["version"] == 2


def test_a_calibration_that_does_not_help_is_kept_but_not_used(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    with_results(client, 10, HARSH)
    monkeypatch.setattr(Evaluation, "helps", False)
    assert client.post("/calibrations").json()["in_use"] is False
    assert scoreboard.current_calibration() is None
    with open_session() as session:
        assert session.query(CalibrationRun).count() == 1
