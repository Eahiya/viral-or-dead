import pytest

from vod_model.hazard import average_watch_time, retention_curve


def test_retention_is_the_running_product() -> None:
    assert retention_curve([0.1, 0.5], [1, 1]) == pytest.approx([1.0, 0.9, 0.45])


def test_partial_last_second_loses_proportionally_fewer_viewers() -> None:
    assert retention_curve([0.19], [0.5]) == pytest.approx([1.0, 0.9])


def test_curve_never_rises_and_stays_in_range() -> None:
    curve = retention_curve([0.0, 0.3, 1.0, 0.2], [1] * 4)
    assert all(a >= b for a, b in zip(curve, curve[1:], strict=False))
    assert curve[-1] == 0


@pytest.mark.parametrize("bad", [-0.1, 1.1, float("nan")])
def test_rejects_impossible_hazards(bad: float) -> None:
    with pytest.raises(ValueError, match="between 0 and 1"):
        retention_curve([bad], [1])


def test_rejects_mismatched_lengths() -> None:
    with pytest.raises(ValueError):
        retention_curve([0.1], [1, 1])


def test_average_watch_time_is_the_area_under_the_curve() -> None:
    assert average_watch_time([1, 1, 1], [1, 1]) == 2
    assert average_watch_time([1.0, 0.5, 0.5], [1, 0.5]) == pytest.approx(0.75 + 0.25)
