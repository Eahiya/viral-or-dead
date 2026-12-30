import subprocess
from pathlib import Path

import pytest
from pydantic import ValidationError

from vod_analysis import VideoInfo, probe
from vod_analysis.edits import (
    AnyOperation,
    HookText,
    InvalidPlan,
    Move,
    Piece,
    Remove,
    Speed,
    Trim,
    compile_plan,
    describe,
    render_final,
    render_preview,
)
from vod_analysis.faces import extract_faces
from vod_analysis.frames import jpeg_at
from vod_analysis.probe import frame_rate
from vod_analysis.text import extract_text
from vod_analysis.visuals import extract_visuals


def pieces(*operations: AnyOperation, duration: float = 10) -> list[Piece]:
    return list(compile_plan(operations, duration).pieces)


def test_each_operation_gives_the_expected_pieces() -> None:
    assert pieces(Trim(start=2, end=9)) == [(2, 9, 1)]
    assert pieces(Remove(start=4, end=6)) == [(0, 4, 1), (6, 10, 1)]
    assert pieces(Move(start=6, end=8, to=0)) == [(6, 8, 1), (0, 6, 1), (8, 10, 1)]
    assert pieces(Move(start=0, end=2, to=10)) == [(2, 10, 1), (0, 2, 1)]
    assert pieces(Speed(start=4, end=6, factor=2)) == [(0, 4, 1), (4, 6, 2), (6, 10, 1)]


def test_operations_combine_and_their_order_does_not_matter() -> None:
    plan: list[AnyOperation] = [
        Remove(start=0, end=1),
        Move(start=7, end=8, to=1),
        Speed(start=3, end=5, factor=2),
        HookText(text="Wait for it"),
    ]
    cut = compile_plan(plan, 10)
    assert cut.pieces == ((7, 8, 1), (1, 3, 1), (3, 5, 2), (5, 7, 1), (8, 10, 1))
    assert cut.duration == pytest.approx(8)
    assert compile_plan(plan[::-1], 10) == cut


@pytest.mark.parametrize(
    ("operations", "message"),
    [
        ([], "no operations"),
        ([Remove(start=-1, end=2)], "runs from 0"),
        ([Remove(start=8, end=11)], "runs from 0"),
        ([Remove(start=5, end=4)], "runs from 0"),
        ([Remove(start=5, end=5.05)], "at least 0.2"),
        ([Remove(start=1, end=4), Speed(start=3, end=5, factor=1.5)], "overlap"),
        ([Trim(start=2, end=9), Remove(start=1, end=3)], "overlap"),
        ([Move(start=1, end=3, to=2)], "inside another"),
        ([Move(start=1, end=3, to=5), Remove(start=4, end=6)], "inside another"),
        ([Move(start=1, end=3, to=3)], "already plays there"),
        ([Move(start=1, end=3, to=12)], "runs from 0"),
        ([Trim(start=0, end=2.5)], "would be left"),
        ([HookText(text="one"), HookText(text="two")], "at most one"),
        ([HookText(text="go 🚀")], "cannot be drawn: 🚀"),
        ([HookText(text="two\nlines")], "cannot be drawn"),
    ],
)
def test_impossible_plans_are_refused(operations: list[AnyOperation], message: str) -> None:
    with pytest.raises(InvalidPlan, match=message):
        compile_plan(operations, 10)


def test_a_time_must_be_a_real_number() -> None:
    with pytest.raises(ValidationError):
        Remove(start=float("nan"), end=4)


def test_an_operation_is_described_in_plain_words() -> None:
    assert describe(Remove(start=1.96, end=62.5)) == "Remove 0:02.0 to 1:02.5"


def render(source: Path, tmp_path: Path, *operations: AnyOperation) -> tuple[Path, VideoInfo]:
    info = probe(source)
    target = tmp_path / "preview.mp4"
    cut = compile_plan(operations, info.duration)
    render_preview(source, info, cut, target)
    made = probe(target)
    assert made.duration == pytest.approx(cut.duration, abs=0.1)
    assert made.has_audio == info.has_audio
    return target, made


def test_a_rendered_edit_moves_the_cut(still_then_busy: Path, tmp_path: Path) -> None:
    path, info = render(still_then_busy, tmp_path, Trim(start=2, end=6))
    assert extract_visuals(path, info).cuts == [pytest.approx(1, abs=0.05)]


def test_a_move_a_speed_up_and_a_text_render_together(text_and_face: Path, tmp_path: Path) -> None:
    path, info = render(
        text_and_face,
        tmp_path,
        Move(start=5, end=8, to=0),
        Speed(start=2, end=4, factor=2),
        HookText(text="Nobody tells you this", seconds=2),
    )
    assert info.duration == pytest.approx(7, abs=0.1)
    lines = [" ".join(li.text for li in s.lines) for s in extract_text(path, info).samples]
    assert "Nobody tells you this" in lines[0]
    assert "Nobody" not in lines[5]
    assert extract_faces(path, info).samples[0].largest > 0


def test_short_audio_and_rotated_video_render(
    short_audio: Path, rotated: Path, tmp_path: Path
) -> None:
    render(short_audio, tmp_path, Remove(start=1, end=2))
    _, info = render(rotated, tmp_path, Remove(start=1, end=2))
    assert info.is_vertical


def test_a_single_frame_can_be_read_as_a_jpeg(still_then_busy: Path) -> None:
    info = probe(still_then_busy)
    for time in (0, info.duration / 2, info.duration):
        assert jpeg_at(still_then_busy, info, time).startswith(b"\xff\xd8")


def test_the_final_cut_keeps_size_and_frame_rate_and_reports_progress(
    slow_and_large: Path, tmp_path: Path
) -> None:
    info = probe(slow_and_large)
    target = tmp_path / "final.mp4"
    shares: list[float] = []
    cut = compile_plan([Move(start=3, end=4, to=0), Speed(start=1, end=2, factor=2)], info.duration)
    render_final(slow_and_large, info, cut, target, shares.append)
    made = probe(target)
    # 1440 by 2560 comes down to what Instagram shows.
    assert (made.width, made.height) == (1080, 1920)
    assert frame_rate(target) == 25
    assert made.duration == pytest.approx(3.5, abs=0.1)
    assert shares and shares == sorted(shares) and shares[-1] == pytest.approx(1, abs=0.1)


def test_a_failed_render_is_an_error_and_not_a_file_without_an_end(
    no_audio: Path, tmp_path: Path
) -> None:
    info = probe(no_audio)
    cut = compile_plan([Remove(start=0, end=1)], info.duration)
    with pytest.raises(subprocess.CalledProcessError):
        render_final(no_audio, info, cut, tmp_path / "missing" / "final.mp4")
