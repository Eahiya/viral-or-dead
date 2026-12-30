from pathlib import Path
from uuid import UUID, uuid4

import pytest
from sqlalchemy import Engine

from vod_analysis import STEPS, StepName, VideoInfo, probe
from vod_analysis.progress import Progress
from vod_analysis.speech import Speech
from vod_api.db import open_session
from vod_api.models import Analysis, StepResult
from vod_api.storage import LocalStorage
from vod_worker import tasks


@pytest.fixture(autouse=True)
def no_outside_services(monkeypatch: pytest.MonkeyPatch) -> None:
    """The speech model has its own tests. Here it always hears nothing."""

    def silent(_: Path, info: VideoInfo, __: Progress) -> Speech | None:
        return Speech(language=None, words=[]) if info.has_audio else None

    monkeypatch.setattr(STEPS["speech"], "run", silent)
    monkeypatch.setattr(tasks, "announce", lambda *_: None)
    monkeypatch.setattr(tasks, "get_redis", lambda: None)


def add_analysis(storage: LocalStorage, video: Path, tmp_path: Path) -> UUID:
    row = Analysis(id=uuid4(), filename="a.mp4", video=probe(video).model_dump(), status="queued")
    copy = tmp_path / "copy.mp4"
    copy.write_bytes(video.read_bytes())
    storage.put(row.video_key, copy)
    with open_session() as session, session.begin():
        session.add(row)
        return row.id


def load(analysis_id: UUID) -> Analysis:
    with open_session() as session:
        row = session.get(Analysis, analysis_id)
        assert row is not None
        return row


def patch_step(monkeypatch: pytest.MonkeyPatch, name: StepName, error: Exception | None) -> None:
    def run(*_: object) -> None:
        if error:
            raise error

    monkeypatch.setattr(STEPS[name], "run", run)


def test_a_job_produces_features_and_a_labelled_curve(
    database: Engine, storage: LocalStorage, still_then_busy: Path, tmp_path: Path
) -> None:
    analysis_id = add_analysis(storage, still_then_busy, tmp_path)
    tasks.analyse(str(analysis_id))
    row = load(analysis_id)
    assert (row.status, row.stage, row.error) == ("done", None, None)
    assert row.features is not None and len(row.features["seconds"]) == 6
    assert row.prediction is not None
    assert row.prediction["source"] == "Heuristic estimate"
    assert len(row.prediction["points"]) == 7


def test_a_video_without_audio_works(
    database: Engine, storage: LocalStorage, no_audio: Path, tmp_path: Path
) -> None:
    analysis_id = add_analysis(storage, no_audio, tmp_path)
    tasks.analyse(str(analysis_id))
    row = load(analysis_id)
    assert row.status == "done"
    assert row.features is not None
    assert all(s["loudness_db"] is None for s in row.features["seconds"])


def test_every_stage_is_saved_in_order(
    database: Engine,
    storage: LocalStorage,
    still_then_busy: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    analysis_id = add_analysis(storage, still_then_busy, tmp_path)
    seen: list[str | None] = []

    def look(*_: object) -> None:
        stage = load(analysis_id).stage
        if stage not in seen:
            seen.append(stage)

    monkeypatch.setattr(tasks, "announce", look)
    tasks.analyse(str(analysis_id))
    assert seen == [*STEPS, "prediction", None]


def test_a_failure_is_recorded_without_internal_details(
    database: Engine,
    storage: LocalStorage,
    still_then_busy: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    analysis_id = add_analysis(storage, still_then_busy, tmp_path)
    patch_step(monkeypatch, "visuals", RuntimeError("/secret/path broke"))
    tasks.analyse(str(analysis_id))
    row = load(analysis_id)
    assert row.status == "failed"
    assert row.error is not None
    assert "secret" not in row.error


def test_running_again_repeats_only_unfinished_steps(
    database: Engine,
    storage: LocalStorage,
    still_then_busy: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    analysis_id = add_analysis(storage, still_then_busy, tmp_path)
    with monkeypatch.context() as broken:
        patch_step(broken, "text", RuntimeError("broken"))
        tasks.analyse(str(analysis_id))
    assert load(analysis_id).status == "failed"

    for finished in ("visuals", "audio", "faces"):
        patch_step(monkeypatch, finished, AssertionError("ran twice"))
    tasks.analyse(str(analysis_id))
    assert load(analysis_id).status == "done"


def test_a_new_step_version_is_not_served_from_an_old_result(
    database: Engine, storage: LocalStorage, no_audio: Path, tmp_path: Path
) -> None:
    steps = tasks.StoredSteps(add_analysis(storage, no_audio, tmp_path))
    steps.put("visuals", "1", {"result": 1})
    assert steps.get("visuals", "2") is None
    steps.put("visuals", "2", {"result": 2})
    assert steps.get("visuals", "2") == {"result": 2}


def test_deleting_during_a_job_stops_it_and_leaves_nothing(
    database: Engine,
    storage: LocalStorage,
    still_then_busy: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    analysis_id = add_analysis(storage, still_then_busy, tmp_path)
    real = STEPS["visuals"].run

    def delete_then_measure(path: Path, info: VideoInfo, progress: Progress) -> object:
        with open_session() as session, session.begin():
            session.delete(session.get(Analysis, analysis_id))
        return real(path, info, lambda _: None)

    monkeypatch.setattr(STEPS["visuals"], "run", delete_then_measure)
    tasks.analyse(str(analysis_id))
    with open_session() as session:
        assert session.get(Analysis, analysis_id) is None
        assert session.query(StepResult).count() == 0
