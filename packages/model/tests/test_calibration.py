import numpy as np
import pytest
from model_cases import FAST_CUTS, LIVELY, STILL, build, steady
from pydantic import ValidationError

from vod_analysis import Features
from vod_model import Calibration, Insights, Reel, calibrate, evaluate, outcome, predict
from vod_model.calibration import Fit
from vod_model.curves import (
    biggest_drop,
    observed_curve,
    predicted_curve,
    real_average_watch,
    real_drop,
    steady_curve,
    steady_rate,
)
from vod_model.evaluation import average_curve, duration_only
from vod_model.heuristic import flawless_score

HARSH = Calibration(version=3, reels=20, base=1.8, opening=2.0, signals=1.5)


def video(seconds: int, still_from: int | None = None) -> Features:
    split = seconds if still_from is None else still_from
    return build(
        seconds,
        [c for c in map(float, range(1, seconds)) if c < split],
        [LIVELY] * split + [STILL] * (seconds - split),
        steady(seconds),
    )


def simulated(features: Features, truth: Calibration, kind: str) -> Reel:
    """Results that would come in if the truth were these multipliers. For tests only."""
    prediction = predict(features, truth)
    curve = predicted_curve(prediction)
    if kind == "watch":
        return Reel(features, Insights(average_watch=prediction.average_watch))
    if kind == "skip":
        return Reel(features, Insights(skip_rate=1 - float(curve.at(3.0))))
    points = [{"time": p.time, "share": p.retention} for p in prediction.points]
    return Reel(features, Insights.model_validate({"retention": points}))


def many(truth: Calibration, kinds: tuple[str, ...] = ("graph", "watch", "skip")) -> list[Reel]:
    shapes = [(8 + 3 * i, None if i % 3 == 0 else 3 + i) for i in range(20)]
    return [
        simulated(video(seconds, still), truth, kinds[i % len(kinds)])
        for i, (seconds, still) in enumerate(shapes)
    ]


def test_multipliers_change_the_curve_and_the_label() -> None:
    features = video(20, 8)
    rules, trained = predict(features), predict(features, HARSH)
    assert trained.source == "Trained model v3"
    assert trained.calibration == HARSH
    assert trained.score < rules.score
    assert flawless_score(20, HARSH) < flawless_score(20)
    ones = Calibration(version=1, reels=10, base=1, opening=1, signals=1)
    assert predict(features, ones).points == rules.points


def test_the_fast_curve_used_for_fitting_is_the_real_one() -> None:
    features = video(20, 8)
    fast = Fit(Reel(features, Insights(average_watch=5))).curve(np.array([1.8, 2.0, 1.5]))
    assert fast.shares == pytest.approx(predicted_curve(predict(features, HARSH)).shares, abs=1e-3)


def test_calibration_moves_towards_what_really_happened() -> None:
    found = calibrate(many(HARSH), version=1)
    assert found.reels == 20
    assert 1.3 < found.base < 2.1
    assert 1.3 < found.opening < 2.3
    assert 1.0 < found.signals < 1.9


@pytest.mark.parametrize("kind", ["graph", "watch", "skip"])
def test_each_kind_of_result_is_enough_on_its_own(kind: str) -> None:
    reels = many(HARSH, (kind,))
    found = calibrate(reels, version=1)
    for reel in reels:
        real = predict(reel.features, HARSH).score
        assert abs(predict(reel.features, found).score - real) < abs(
            predict(reel.features).score - real
        )


def test_a_single_reel_can_only_nudge_the_rules() -> None:
    extreme = Calibration(version=1, reels=1, base=8, opening=5, signals=5)
    one = calibrate([simulated(video(20, 8), extreme, "watch")], version=1)
    assert max(one.base, one.opening, one.signals) < 3


def test_results_that_match_the_rules_change_nothing() -> None:
    ones = Calibration(version=1, reels=1, base=1, opening=1, signals=1)
    found = calibrate(many(ones), version=1)
    assert (found.base, found.opening, found.signals) == pytest.approx((1, 1, 1), abs=0.03)


def test_leave_one_out_shows_that_calibrating_helped() -> None:
    result = evaluate(many(HARSH))
    assert result.helps
    assert (result.reels, result.with_graph) == (20, 7)
    by_method = {s.method: s for s in result.scores}
    assert by_method["calibrated"].mismatch < by_method["average_curve"].mismatch
    assert by_method["calibrated"].retention_error is not None
    assert by_method["heuristic"].retention_error is not None
    assert by_method["calibrated"].retention_error < by_method["heuristic"].retention_error


def test_the_reel_being_judged_is_never_learned_from() -> None:
    """With one odd reel, a model that had seen it would do better on it than one that had not."""
    features = video(20)
    normal = [Reel(features, Insights(average_watch=10)) for _ in range(5)]
    odd = Reel(features, Insights(average_watch=2))
    result = evaluate([*normal, odd])
    average = next(s for s in result.scores if s.method == "average_curve")
    # 5 normal reels, each off by (10 - 2) / 5; the odd one off by the full 8 s.
    assert average.watch_error == pytest.approx((5 * 8 / 5 + 8) / 6, abs=0.05)


def test_noise_gives_no_false_victory() -> None:
    """Results that have nothing to do with the video: the baselines should win, and it shows."""
    rng = np.random.default_rng(7)
    features = [video(15, still) for still in (2, 5, 8, 11, None) * 4]
    reels = [Reel(f, Insights(average_watch=float(rng.uniform(4.0, 4.4)))) for f in features]
    result = evaluate(reels)
    assert result.mismatch("average_curve") < result.mismatch("calibrated")


def test_steady_curves_have_the_average_they_were_made_for() -> None:
    curve = steady_curve(30.0, steady_rate(30.0, 0.4))
    assert curve.average_watch / 30 == pytest.approx(0.4, abs=0.005)
    assert steady_curve(4.5, 0.1).times.tolist() == [0, 1, 2, 3, 4, 4.5]


def test_the_duration_baseline_follows_the_length() -> None:
    training = [steady_curve(d, steady_rate(d, s)) for d, s in ((10, 0.7), (20, 0.5), (40, 0.3))]
    assert duration_only(training, 20).average_watch / 20 == pytest.approx(0.5, abs=0.01)
    assert duration_only(training, 40).average_watch / 40 == pytest.approx(0.3, abs=0.01)
    # Nothing can be learned about length from videos that are all equally long.
    assert duration_only(training[:1] * 3, 40).average_watch / 40 == pytest.approx(0.7, abs=0.01)


def test_the_average_baseline_is_the_mean_curve() -> None:
    made = average_curve([steady_curve(10, 0.1), steady_curve(20, 0.05)], 30)
    assert made.at(30.0) == pytest.approx(np.exp(-1))


def test_a_partial_graph_is_compared_only_where_it_was_entered() -> None:
    insights = Insights.model_validate(
        {"retention": [{"time": 0, "share": 1}, {"time": 5, "share": 0.5}]}
    )
    reel = Reel(video(20), insights)
    assert real_average_watch(reel) is None
    assert real_drop(reel) is None
    assert observed_curve(reel).at(20.0) == pytest.approx(0.5**4)


def test_a_full_graph_gives_the_average_watch_and_the_drop() -> None:
    shares = [1, 0.6, 0.55, 0.5, 0.48, 0.46, 0.2, 0.19, 0.18, 0.17, 0.16]
    points = [{"time": t, "share": s} for t, s in enumerate(shares)]
    reel = Reel(video(10), Insights.model_validate({"retention": points}))
    assert real_average_watch(reel) == pytest.approx(sum(shares) - 0.58)
    # The larger loss in the opening does not count, because every video has one.
    assert real_drop(reel) == 5
    assert biggest_drop(steady_curve(4, 0.1), 4) is None


def test_replays_count_as_one_full_watch() -> None:
    reel = Reel(video(10), Insights(average_watch=14))
    assert real_average_watch(reel) == 10


@pytest.mark.parametrize(
    "bad",
    [
        {},
        {"average_watch": 0},
        {"average_watch": float("nan")},
        {"skip_rate": 42},
        {"skip_rate": 0.4, "skip_second": 0},
        {"retention": []},
        {"retention": [{"time": 0, "share": 1}]},
        {"retention": [{"time": 2, "share": 0.5}, {"time": 2, "share": 0.4}]},
        {"retention": [{"time": 2, "share": 1.2}]},
        {"average_watch": 5, "views": 100},
    ],
)
def test_impossible_results_are_refused(bad: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        Insights.model_validate(bad)


def test_results_must_fit_the_video() -> None:
    with pytest.raises(ValueError, match="before 3.0 s"):
        Insights(skip_rate=0.4).check_against(3.0)
    long = Insights.model_validate({"retention": [{"time": 30, "share": 0.1}]})
    with pytest.raises(ValueError, match="past the end"):
        long.check_against(20.4)
    long.check_against(29.2)


def test_a_prediction_is_judged_by_its_own_range() -> None:
    prediction = predict(build(20, FAST_CUTS, [LIVELY] * 20, steady(20)))
    hit = outcome(prediction, Insights(average_watch=prediction.average_watch, skip_rate=0.9))
    assert hit.inside and hit.judged_by == "average watch time"
    assert hit.predicted_skip is not None and 0 < hit.predicted_skip < 0.5
    assert not outcome(prediction, Insights(average_watch=1)).inside
    miss = outcome(prediction, Insights(skip_rate=0.9))
    assert not miss.inside and miss.judged_by == "skip rate"
    graph = Insights.model_validate({"retention": [{"time": 20, "share": 0.0}]})
    assert not outcome(prediction, graph).inside
