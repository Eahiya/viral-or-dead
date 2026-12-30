from datetime import UTC, datetime
from pathlib import Path
from uuid import UUID, uuid4

import pytest
from pydantic import SecretStr
from sqlalchemy import Engine

from vod_agent import Usage
from vod_analysis import STEPS, Features, StepName, VideoInfo, probe
from vod_analysis.progress import Progress
from vod_analysis.speech import Speech
from vod_api.db import open_session
from vod_api.jobs import QueueUnavailable
from vod_api.models import Analysis, CalibrationRun, CutRun, FixRun, Job, StepResult
from vod_api.settings import Settings
from vod_api.storage import LocalStorage
from vod_model import Calibration, Prediction, predict
from vod_worker import tasks


class FakeQueue:
    def __init__(self) -> None:
        self.jobs: list[tuple[UUID, Job]] = []
        self.down = False

    def enqueue(self, analysis_id: UUID, job: Job) -> None:
        if self.down:
            raise QueueUnavailable
        # The report must not open before there is a run to follow.
        assert load(analysis_id).status == "running"
        self.jobs.append((analysis_id, job))

    def is_lost(self, analysis_id: UUID, job: Job) -> bool:
        return False


@pytest.fixture
def queue() -> FakeQueue:
    return FakeQueue()


@pytest.fixture(autouse=True)
def no_outside_services(monkeypatch: pytest.MonkeyPatch, queue: FakeQueue) -> None:
    """The speech model has its own tests. Here it always hears nothing."""

    def silent(_: Path, info: VideoInfo, __: Progress) -> Speech | None:
        return Speech(language=None, words=[]) if info.has_audio else None

    monkeypatch.setattr(STEPS["speech"], "run", silent)
    monkeypatch.setattr(tasks, "announce", lambda *_: None)
    monkeypatch.setattr(tasks, "get_redis", lambda: None)
    monkeypatch.setattr(tasks, "get_queue", lambda: queue)
    # A key on this computer must never be used by a test.
    monkeypatch.setattr(tasks, "get_settings", lambda: Settings(anthropic_api_key=SecretStr("")))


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


def test_a_calibration_in_use_makes_new_predictions(
    database: Engine, storage: LocalStorage, still_then_busy: Path, tmp_path: Path
) -> None:
    numbers = {"reels": 12, "base": 1.5, "opening": 1.2, "signals": 0.8}
    evaluation = {"reels": 12, "with_graph": 0, "with_watch": 0, "with_drop": 0, "scores": []}
    with open_session() as session, session.begin():
        for version, in_use in ((1, True), (2, False)):
            session.add(
                CalibrationRun(
                    version=version,
                    created_at=datetime.now(UTC),
                    calibration={"version": version, **numbers},
                    evaluation=evaluation,
                    in_use=in_use,
                )
            )
    # The newest one did not help, so the rules as written are used again.
    first = add_analysis(storage, still_then_busy, tmp_path)
    tasks.analyse(str(first))
    prediction = load(first).prediction
    assert prediction is not None and prediction["source"] == "Heuristic estimate"

    with open_session() as session, session.begin():
        session.delete(session.get(CalibrationRun, 2))
    second = add_analysis(storage, still_then_busy, tmp_path)
    tasks.analyse(str(second))
    prediction = load(second).prediction
    assert prediction is not None and prediction["source"] == "Trained model v1"
    assert prediction["calibration"]["base"] == 1.5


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


def load_run(analysis_id: UUID) -> FixRun:
    with open_session() as session:
        run = session.get(FixRun, analysis_id)
        assert run is not None
        return run


def test_an_analysis_is_followed_by_tested_fixes(
    database: Engine,
    storage: LocalStorage,
    queue: FakeQueue,
    still_then_busy: Path,
    tmp_path: Path,
) -> None:
    analysis_id = add_analysis(storage, still_then_busy, tmp_path)
    tasks.analyse(str(analysis_id))
    assert queue.jobs == [(analysis_id, "fixes")]
    assert load_run(analysis_id).status == "queued"

    tasks.look_for_fixes(str(analysis_id))
    run = load_run(analysis_id)
    assert (run.status, run.error, run.usage) == ("done", None, None)
    assert run.report is not None and run.report["source"] == "Rule-based"
    assert run.report["combined"]["gain"] > 0
    assert run.steps[-1]["tool"] == "submit_report"
    # The edited copies are gone, and the original is untouched.
    row = load(analysis_id)
    assert row.status == "done"
    assert [p.name for p in storage.root.rglob("*") if p.is_file()] == [Path(row.video_key).name]


def test_without_a_queue_the_report_still_opens(
    database: Engine, storage: LocalStorage, queue: FakeQueue, no_audio: Path, tmp_path: Path
) -> None:
    queue.down = True
    analysis_id = add_analysis(storage, no_audio, tmp_path)
    tasks.analyse(str(analysis_id))
    assert load(analysis_id).status == "done"
    run = load_run(analysis_id)
    assert run.status == "failed" and run.error


def test_a_crash_while_looking_for_fixes_leaves_the_report_alone(
    database: Engine,
    storage: LocalStorage,
    no_audio: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    analysis_id = add_analysis(storage, no_audio, tmp_path)
    tasks.analyse(str(analysis_id))

    def broken(*args: object) -> None:
        usage = args[-1]
        assert isinstance(usage, Usage)
        usage.requests, usage.input_tokens = 1, 500
        raise RuntimeError("/secret/path broke")

    monkeypatch.setattr(tasks, "find_fixes", broken)
    tasks.look_for_fixes(str(analysis_id))
    run = load_run(analysis_id)
    assert run.status == "failed"
    assert run.error is not None and "secret" not in run.error
    # What was spent is known even when the run fails.
    assert run.usage == {"requests": 1, "input_tokens": 500, "output_tokens": 0}
    assert load(analysis_id).status == "done"


def test_deleting_while_looking_for_fixes_leaves_nothing(
    database: Engine,
    storage: LocalStorage,
    no_audio: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    analysis_id = add_analysis(storage, no_audio, tmp_path)
    tasks.analyse(str(analysis_id))

    def delete_everything(*_: object) -> None:
        with open_session() as session, session.begin():
            session.delete(session.get(FixRun, analysis_id))
            session.delete(session.get(Analysis, analysis_id))
        raise RuntimeError("The file is gone")

    monkeypatch.setattr(tasks, "find_fixes", delete_everything)
    tasks.look_for_fixes(str(analysis_id))
    with open_session() as session:
        assert session.query(FixRun).count() == 0


def add_cut(storage: LocalStorage, video: Path, tmp_path: Path) -> UUID:
    """An analysis with fixes, and a new cut waiting to be made."""
    analysis_id = add_analysis(storage, video, tmp_path)
    tasks.analyse(str(analysis_id))
    tasks.look_for_fixes(str(analysis_id))
    with open_session() as session, session.begin():
        session.add(CutRun(analysis_id=analysis_id, status="queued", progress=0))
    return analysis_id


def load_cut(analysis_id: UUID) -> CutRun | None:
    with open_session() as session:
        return session.get(CutRun, analysis_id)


def test_the_new_cut_is_rendered_measured_and_compared(
    database: Engine,
    storage: LocalStorage,
    still_then_busy: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    analysis_id = add_cut(storage, still_then_busy, tmp_path)
    seen: list[str | None] = []

    def look(*_: object) -> None:
        run = load_cut(analysis_id)
        if run and run.stage not in seen:
            seen.append(run.stage)

    monkeypatch.setattr(tasks, "announce", look)
    tasks.make_cut(str(analysis_id))
    run = load_cut(analysis_id)
    assert run is not None and (run.status, run.error) == ("done", None)
    assert seen == ["rendering", *STEPS, None]
    assert run.prediction is not None and run.comparison is not None
    made = probe(storage.local_path(f"{analysis_id}/cut.mp4"))
    assert run.prediction["points"][-1]["time"] == pytest.approx(made.duration, abs=0.01)
    assert run.comparison["score"] == run.prediction["score"]
    # What the quick copy promised, the real file keeps.
    report = load_run(analysis_id).report
    assert report is not None
    assert run.comparison["gain"] == pytest.approx(report["combined"]["gain"], abs=0.02)


def test_a_failed_cut_leaves_the_report_and_no_file(
    database: Engine,
    storage: LocalStorage,
    still_then_busy: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    analysis_id = add_cut(storage, still_then_busy, tmp_path)

    def broken(*_: object) -> None:
        raise RuntimeError("/secret/path broke")

    monkeypatch.setattr(tasks, "render_final", broken)
    tasks.make_cut(str(analysis_id))
    run = load_cut(analysis_id)
    assert run is not None and run.status == "failed"
    assert run.error is not None and "secret" not in run.error
    assert load_run(analysis_id).status == "done"
    assert not storage.local_path(f"{analysis_id}/cut.mp4").exists()


def test_a_cut_that_is_no_longer_wanted_is_not_stored(
    database: Engine,
    storage: LocalStorage,
    still_then_busy: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    analysis_id = add_cut(storage, still_then_busy, tmp_path)

    def drop_then_predict(features: Features, model: Calibration | None) -> Prediction:
        with open_session() as session, session.begin():
            session.delete(session.get(CutRun, analysis_id))
        return predict(features, model)

    monkeypatch.setattr(tasks, "predict", drop_then_predict)
    tasks.make_cut(str(analysis_id))
    assert load_cut(analysis_id) is None
    assert not storage.local_path(f"{analysis_id}/cut.mp4").exists()
