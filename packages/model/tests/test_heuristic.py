import pytest

from vod_analysis import Features, SecondFeatures
from vod_model.heuristic import flawless_score, judge, load_config, predict

LIVELY, STILL = 0.1, 0.0
FAST_CUTS = [float(s) for s in range(1, 10)]


def build(
    seconds: int,
    cuts: list[float],
    motion: list[float],
    loudness: list[float] | None,
    speech: list[float] | None = None,
    text: list[bool] | None = None,
) -> Features:
    """A video where someone talks the whole time unless told otherwise."""
    if speech is None and loudness is not None:
        speech = [1.0] * seconds
    text = text or [False] * seconds
    rows = [
        SecondFeatures(
            second=s,
            length=1,
            position=s / seconds,
            in_hook=s < 3,
            cuts=0,
            since_cut=s + 1 - max((c for c in cuts if c < s + 1), default=0),
            motion=motion[s],
            brightness=0.5,
            contrast=0.2,
            face_present=False,
            face_size=0,
            text_present=text[s],
            text_characters=10 * text[s],
            text_area=0.1 * text[s],
            words=None if speech is None else round(3 * speech[s]),
            speech_share=None if speech is None else speech[s],
            loudness_db=None if loudness is None else loudness[s],
            loudness_change_db=None if loudness is None else 0,
            beat=None if loudness is None else 0,
        )
        for s in range(seconds)
    ]
    return Features(
        duration=seconds,
        first_word_at=next((float(s) for s in range(seconds) if speech and speech[s]), None),
        first_text_at=next((float(s) for s in range(seconds) if text[s]), None),
        loop_similarity=0,
        seconds=rows,
    )


def steady(seconds: int) -> list[float]:
    return [-20.0] * seconds


def test_every_prediction_is_labelled() -> None:
    result = predict(build(5, [], [LIVELY] * 5, steady(5)))
    assert result.source == "Heuristic estimate"
    assert result.config_version == load_config().version


def test_band_contains_the_curve_and_never_rises() -> None:
    result = predict(build(20, [4.0], [LIVELY] * 10 + [STILL] * 10, steady(20)))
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
    drops = predict(build(20, cuts, motion, steady(20))).drops
    assert 10 <= drops[0].second < 15
    assert {e.signal for e in drops[0].evidence} >= {"low_motion"}
    for drop in drops:
        assert drop.evidence
        assert all(e.measured for e in drop.evidence)


def test_no_signal_means_no_drops() -> None:
    cuts = [float(s) for s in range(1, 10)]
    assert predict(build(10, cuts, [LIVELY] * 10, steady(10))).drops == []


def test_at_most_three_drops_and_none_next_to_each_other() -> None:
    drops = predict(build(40, [], [STILL] * 40, steady(40))).drops
    seconds = sorted(d.second for d in drops)
    assert len(seconds) <= 3
    assert all(b - a > 2 for a, b in zip(seconds, seconds[1:], strict=False))


def test_missing_audio_is_not_punished() -> None:
    cuts = [float(s) for s in range(1, 10)]
    unknown = predict(build(10, cuts, [LIVELY] * 10, None))
    normal = predict(build(10, cuts, [LIVELY] * 10, steady(10)))
    assert unknown.points == normal.points


def test_going_quiet_costs_viewers() -> None:
    cuts = [float(s) for s in range(1, 10)]
    quiet = [-20.0] * 5 + [-60.0] * 2 + [-20.0] * 3
    drops = predict(build(10, cuts, [LIVELY] * 10, quiet)).drops
    assert drops[0].second in (5, 6)
    assert [e.signal for e in drops[0].evidence] == ["quiet"]


def test_a_fully_silent_track_counts_as_quiet() -> None:
    cuts = [float(s) for s in range(1, 10)]
    drops = predict(build(10, cuts, [LIVELY] * 10, [-70.0] * 10)).drops
    assert drops[0].evidence[0].signal == "quiet"


def test_a_late_hook_is_named_with_the_time_it_arrives() -> None:
    video = build(
        10, FAST_CUTS, [LIVELY] * 10, steady(10), speech=[0] * 10, text=[False] * 4 + [True] * 6
    )
    drops = predict(video).drops
    assert drops[0].second == 0
    [evidence] = drops[0].evidence
    assert evidence.signal == "no_message"
    assert "first on-screen text comes at 0:04" in evidence.measured


def test_dead_air_later_does_not_claim_something_is_coming() -> None:
    speech = [1.0] * 5 + [0.0] * 5
    drops = predict(build(10, FAST_CUTS, [LIVELY] * 10, steady(10), speech=speech)).drops
    assert drops[0].second == 5
    assert drops[0].evidence[0].measured == "Nothing said and no text on screen"


def test_a_word_late_in_the_second_is_not_called_nothing() -> None:
    speech = [1.0] * 5 + [0.1] + [1.0] * 4
    drops = predict(build(10, FAST_CUTS, [LIVELY] * 10, steady(10), speech=speech)).drops
    assert drops[0].evidence[0].measured == "Little said and no text on screen"


def test_text_alone_is_a_message() -> None:
    text_only = build(10, FAST_CUTS, [LIVELY] * 10, steady(10), [0] * 10, [True] * 10)
    assert predict(text_only).drops == []


def test_talking_softens_a_long_still_shot() -> None:
    still = [STILL] * 10
    talking = predict(build(10, [], still, steady(10), [1.0] * 10, [True] * 10))
    silent = predict(build(10, [], still, steady(10), [0.0] * 10, [True] * 10))
    assert talking.average_watch > silent.average_watch


def test_the_score_is_the_share_of_the_video_watched() -> None:
    result = predict(build(10, FAST_CUTS, [LIVELY] * 10, steady(10)))
    assert result.score == pytest.approx(result.average_watch / 10, abs=0.001)
    assert result.verdict == "viral"


def test_a_dead_video_is_called_dead() -> None:
    quiet = [-80.0] * 60
    assert predict(build(60, [], [STILL] * 60, quiet, speech=[0] * 60)).verdict == "dead"


@pytest.mark.parametrize(
    ("score", "verdict"),
    [(0.55, "viral"), (0.549, "survives"), (0.35, "survives"), (0.349, "dead")],
)
def test_verdict_limits(score: float, verdict: str) -> None:
    assert judge(score, load_config().verdict) == verdict


def test_a_flawless_video_scores_higher_when_it_is_shorter() -> None:
    lively = predict(build(9, FAST_CUTS, [LIVELY] * 9, steady(9)))
    assert flawless_score(9) == pytest.approx(lively.score, abs=1e-4)
    assert flawless_score(9) > flawless_score(30) > flawless_score(90)
