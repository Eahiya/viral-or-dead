from collections.abc import Callable
from pathlib import Path

import pytest
from agent_cases import Gains, make_case, pretend_gains, talking

from vod_agent import Report, Step, Usage, find_fixes
from vod_agent.schema import CAVEAT
from vod_agent.toolbox import MAX_SIMULATIONS, Case, EditPlan, Toolbox
from vod_analysis import STEPS, VideoInfo, measure, probe
from vod_analysis.edits import HookText, Remove, Speed
from vod_analysis.progress import Progress
from vod_analysis.speech import Speech
from vod_analysis.text import ScreenText
from vod_model import predict

Pretend = Callable[[Gains], None]


@pytest.fixture
def pretend(monkeypatch: pytest.MonkeyPatch) -> Pretend:
    return lambda gains: pretend_gains(monkeypatch, gains)


def run(case: Case) -> tuple[Report, list[Step]]:
    steps: list[Step] = []

    def keep(current: list[Step]) -> None:
        steps[:] = current

    report = find_fixes(case, None, keep, Usage())
    assert report.source == "Rule-based"
    assert report.caveat == CAVEAT
    assert all(fix.evidence for fix in report.fixes)
    assert all(step.finding for step in steps)
    return report, steps


def test_a_silent_opening_is_cut_to_the_first_word(pretend: Pretend) -> None:
    pretend(lambda ops: 0.1)
    report, _ = run(make_case(words=talking((3, 12))))
    [fix] = report.fixes
    assert fix.operations == [Remove(start=0, end=2.85)]
    assert "Start at 0:02" in fix.change
    assert fix.gain == 0.1
    assert report.combined and report.combined.operations == fix.operations


def test_text_that_comes_late_is_shown_from_the_start(pretend: Pretend) -> None:
    pretend(lambda ops: 0.1)
    case = make_case(texts=dict.fromkeys(range(4, 12), "Discipline wins"))
    report, _ = run(case)
    assert report.fixes[0].operations == [HookText(text="Discipline wins", seconds=4)]


def test_a_caption_or_a_single_word_is_not_used_as_a_hook(pretend: Pretend) -> None:
    pretend(lambda ops: 0.1)
    texts = dict.fromkeys(range(4, 12), "Discipline wins")
    for case in (
        make_case(texts=texts, words=talking((4, 12))),
        make_case(texts=dict.fromkeys(range(4, 12), "so")),
    ):
        report, _ = run(case)
        assert isinstance(report.fixes[0].operations[0], Remove)


def test_when_the_first_idea_does_not_help_the_next_one_is_tried(pretend: Pretend) -> None:
    pretend(lambda ops: 0.1 if isinstance(ops[0], Remove) else 0.004)
    case = make_case(texts=dict.fromkeys(range(4, 12), "Discipline wins"))
    report, steps = run(case)
    assert report.fixes[0].operations == [Remove(start=0, end=3.85)]
    assert [s.tool for s in steps].count("simulate_edit") == 2


def test_edits_are_added_one_at_a_time_and_only_kept_when_they_add_something(
    pretend: Pretend,
) -> None:
    gains = {1: 0.05, 2: 0.052}
    pretend(lambda ops: gains.get(len(ops), 0))
    case = make_case(24, words=talking((3, 10), (12, 18), (20, 24)))
    report, _ = run(case)
    edits = [fix for fix in report.fixes if fix.operations]
    assert len(edits) == 1 and edits[0].gain == 0.05
    assert report.combined and len(report.combined.operations) == 1
    # What could not be fixed by an edit becomes advice, after the tested fixes.
    assert report.fixes[0].operations and not report.fixes[-1].operations
    assert report.fixes[-1].gain is None


def test_no_more_simulations_are_run_than_allowed(pretend: Pretend) -> None:
    pretend(lambda ops: 0.0)
    case = make_case(24, words=talking((3, 10), (12, 18), (20, 24)), still=range(24))
    report, steps = run(case)
    assert [s.tool for s in steps].count("simulate_edit") == MAX_SIMULATIONS
    assert report.combined is None
    assert all(not fix.operations for fix in report.fixes)


def test_a_dull_stretch_plays_faster_but_never_while_someone_talks(pretend: Pretend) -> None:
    pretend(lambda ops: 0.1)
    texts = dict.fromkeys(range(12), "Read this")
    report, _ = run(make_case(texts=texts, still=range(5, 12)))
    assert isinstance(report.fixes[0].operations[0], Speed)
    report, steps = run(make_case(texts=texts, still=range(5, 12), words=talking((0, 12))))
    assert "simulate_edit" not in [s.tool for s in steps]
    assert all(not fix.operations for fix in report.fixes)


def test_a_stretch_with_much_to_read_is_not_sped_up(pretend: Pretend) -> None:
    pretend(lambda ops: 0.1)
    texts = dict.fromkeys(range(12), "Three habits that changed how I work every day")
    report, steps = run(make_case(texts=texts, still=range(5, 12)))
    assert "simulate_edit" not in [s.tool for s in steps]
    assert report.fixes and all(not fix.operations for fix in report.fixes)


def test_quiet_sound_gives_advice(pretend: Pretend) -> None:
    report, _ = run(make_case(words=talking((0, 12)), quiet=[6]))
    assert [(f.second, f.change) for f in report.fixes] == [(6, "Bring the sound up at 0:06.")]
    assert report.combined is None


def test_a_video_without_weak_moments_needs_no_fixes() -> None:
    report, _ = run(make_case(words=talking((0, 12))))
    assert report.fixes == [] and report.combined is None


def test_a_real_edit_is_rendered_and_measured_again(
    still_then_busy: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Still, silent footage for 3 s, then movement. Only the speech model is replaced."""

    def silent(_: Path, info: VideoInfo, __: Progress) -> Speech:
        return Speech(language=None, words=[])

    monkeypatch.setattr(STEPS["speech"], "run", silent)

    class Kept(dict[str, dict[str, object]]):
        def get(self, step: str, version: str) -> None:  # type: ignore[override]
            return None

        def put(self, step: str, version: str, data: dict[str, object]) -> None:
            self[step] = data

    kept = Kept()
    info = probe(still_then_busy)
    features = measure(still_then_busy, info, kept, lambda *_: None)
    text = ScreenText.model_validate(kept["text"]["result"])
    case = Case(still_then_busy, info, features, predict(features), [3.0], None, text)
    report, _ = run(case)
    assert report.combined is not None and report.combined.gain > 0.005

    box = Toolbox(case, lambda _: None)
    shorter = box.simulate_edit(EditPlan(operations=[Remove(start=0, end=2)]))
    # What any shorter video wins is not credited to the edit.
    assert shorter.from_length > 0 and shorter.gain > 0
    change = shorter.score - case.prediction.score
    assert change == pytest.approx(shorter.gain + shorter.from_length, abs=2e-4)
