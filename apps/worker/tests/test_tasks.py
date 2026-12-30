from pathlib import Path
from uuid import UUID, uuid4

import pytest
from sqlalchemy import Engine

from vod_analysis import extract_audio, extract_visuals, probe
from vod_api.db import open_session
from vod_api.models import Analysis
from vod_api.storage import LocalStorage
from vod_worker import tasks


def add_analysis(storage: LocalStorage, video: Path, tmp_path: Path) -> UUID:
    info = probe(video)
    row = Analysis(id=uuid4(), filename="a.mp4", video=info.model_dump(), status="queued")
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


def test_a_job_produces_features_and_a_labelled_curve(
    database: Engine, storage: LocalStorage, still_then_busy: Path, tmp_path: Path
) -> None:
    analysis_id = add_analysis(storage, still_then_busy, tmp_path)
    tasks.analyse(str(analysis_id))
    row = load(analysis_id)
    assert (row.status, row.stage, row.error) == ("done", None, None)
    assert row.features is not None and len(row.features) == 6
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
    assert all(f["loudness_db"] is None for f in row.features)


def test_stages_are_saved_as_they_start(
    database: Engine,
    storage: LocalStorage,
    still_then_busy: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    analysis_id = add_analysis(storage, still_then_busy, tmp_path)
    seen: list[tuple[str, str | None]] = []

    def spy(path: Path, info: object) -> list[float] | None:
        row = load(analysis_id)
        seen.append((row.status, row.stage))
        return extract_audio(path, info)  # type: ignore[arg-type]

    monkeypatch.setattr("vod_worker.tasks.extract_audio", spy)
    tasks.analyse(str(analysis_id))
    assert seen == [("running", "audio")]


def test_a_failure_is_recorded_without_internal_details(
    database: Engine,
    storage: LocalStorage,
    still_then_busy: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    analysis_id = add_analysis(storage, still_then_busy, tmp_path)

    def explode(*_: object) -> None:
        raise RuntimeError("/secret/path broke")

    monkeypatch.setattr("vod_worker.tasks.extract_visuals", explode)
    tasks.analyse(str(analysis_id))
    row = load(analysis_id)
    assert row.status == "failed"
    assert row.error is not None
    assert "secret" not in row.error


def test_deleting_during_a_job_stops_it_quietly(
    database: Engine,
    storage: LocalStorage,
    still_then_busy: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    analysis_id = add_analysis(storage, still_then_busy, tmp_path)

    def delete_then_extract(path: Path, info: object) -> object:
        result = extract_visuals(path, info)  # type: ignore[arg-type]
        with open_session() as session, session.begin():
            session.delete(session.get(Analysis, analysis_id))
        return result

    monkeypatch.setattr("vod_worker.tasks.extract_visuals", delete_then_extract)
    tasks.analyse(str(analysis_id))
    with open_session() as session:
        assert session.get(Analysis, analysis_id) is None
