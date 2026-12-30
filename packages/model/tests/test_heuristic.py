from vod_analysis.features import build_rows
from vod_model.heuristic import load_config, predict

LIVELY, STILL = 0.1, 0.0


def steady(seconds: int) -> list[float]:
    return [-20.0] * seconds


def test_every_prediction_is_labelled() -> None:
    result = predict(build_rows(5, [], [LIVELY] * 5, steady(5)))
    assert result.source == "Heuristic estimate"
    assert result.config_version == load_config().version


def test_band_contains_the_curve_and_never_rises() -> None:
    result = predict(build_rows(20, [4.0], [LIVELY] * 10 + [STILL] * 10, steady(20)))
    assert len(result.points) == 21
    for p in result.points:
        assert 0 <= p.low <= p.retention <= p.high <= 1
    for line in ("low", "retention", "high"):
        values = [getattr(p, line) for p in result.points]
        assert values == sorted(values, reverse=True)
    assert result.average_watch_low < result.average_watch < result.average_watch_high


def test_a_dull_stretch_is_found_with_evidence() -> None:
    cuts = [float(s) for s in range(1, 10)] + [15.0, 16.0, 17.0, 18.0, 19.0]
    motion = [LIVELY] * 10 + [STILL] * 5 + [LIVELY] * 5
    drops = predict(build_rows(20, cuts, motion, steady(20))).drops
    assert 10 <= drops[0].second < 15
    assert {e.signal for e in drops[0].evidence} >= {"low_motion"}
    for drop in drops:
        assert drop.evidence
        assert all(e.measured for e in drop.evidence)


def test_no_signal_means_no_drops() -> None:
    cuts = [float(s) for s in range(1, 10)]
    assert predict(build_rows(10, cuts, [LIVELY] * 10, steady(10))).drops == []


def test_at_most_three_drops_and_none_next_to_each_other() -> None:
    drops = predict(build_rows(40, [], [STILL] * 40, steady(40))).drops
    seconds = sorted(d.second for d in drops)
    assert len(seconds) <= 3
    assert all(b - a > 2 for a, b in zip(seconds, seconds[1:], strict=False))


def test_missing_audio_is_not_punished() -> None:
    cuts = [float(s) for s in range(1, 10)]
    unknown = predict(build_rows(10, cuts, [LIVELY] * 10, None))
    normal = predict(build_rows(10, cuts, [LIVELY] * 10, steady(10)))
    assert unknown.points == normal.points


def test_going_quiet_costs_viewers() -> None:
    cuts = [float(s) for s in range(1, 10)]
    quiet = [-20.0] * 5 + [-60.0] * 2 + [-20.0] * 3
    drops = predict(build_rows(10, cuts, [LIVELY] * 10, quiet)).drops
    assert drops[0].second in (5, 6)
    assert [e.signal for e in drops[0].evidence] == ["quiet"]


def test_a_fully_silent_track_counts_as_quiet() -> None:
    cuts = [float(s) for s in range(1, 10)]
    drops = predict(build_rows(10, cuts, [LIVELY] * 10, [-70.0] * 10)).drops
    assert drops[0].evidence[0].signal == "quiet"
