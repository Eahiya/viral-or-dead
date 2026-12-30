import time
from pathlib import Path

import pytest

from vod_analysis import InvalidVideo, extract_audio, extract_visuals, probe
from vod_analysis.features import build_rows


def test_probe_reads_real_properties(still_then_busy: Path) -> None:
    info = probe(still_then_busy)
    assert (info.width, info.height, info.has_audio, info.is_vertical) == (180, 320, True, True)
    assert info.duration == pytest.approx(6, abs=0.1)


def test_landscape_without_audio_is_accepted(no_audio: Path) -> None:
    info = probe(no_audio)
    assert not info.has_audio
    assert not info.is_vertical


def test_rotation_flag_counts_as_vertical(rotated: Path) -> None:
    info = probe(rotated)
    assert (info.width, info.height) == (180, 320)


def test_length_limits(too_short: Path, too_long: Path) -> None:
    with pytest.raises(InvalidVideo, match="3 to 90 seconds"):
        probe(too_short)
    with pytest.raises(InvalidVideo, match="3 to 90 seconds"):
        probe(too_long)


def test_content_decides_not_the_extension(webm: Path, tmp_path: Path) -> None:
    text = tmp_path / "fake.mp4"
    text.write_text("not a video")
    playlist = tmp_path / "playlist.mp4"
    playlist.write_text("#EXTM3U\n#EXTINF:5,\nfile:///etc/passwd\n")
    for path in (webm, text, playlist):
        with pytest.raises(InvalidVideo, match="MP4 or MOV"):
            probe(path)


def test_finds_the_cut_and_the_change_in_motion(still_then_busy: Path) -> None:
    visuals = extract_visuals(still_then_busy, probe(still_then_busy))
    assert visuals.cuts == pytest.approx([3.0], abs=0.1)
    assert len(visuals.motion) == 6
    assert max(visuals.motion[:3]) < 0.001
    assert min(visuals.motion[3:]) > 0.005


def test_loudness_tracks_silence_and_sound(still_then_busy: Path) -> None:
    loudness = extract_audio(still_then_busy, probe(still_then_busy))
    assert loudness is not None
    assert len(loudness) == 6
    assert max(loudness[:3]) < -60
    assert min(loudness[3:]) > -30


def test_no_audio_track_is_unknown_not_silent(no_audio: Path) -> None:
    assert extract_audio(no_audio, probe(no_audio)) is None


def test_audio_shorter_than_video_is_padded_with_silence(short_audio: Path) -> None:
    loudness = extract_audio(short_audio, probe(short_audio))
    assert loudness is not None
    assert len(loudness) == 5
    assert loudness[4] < -60


def test_rows_carry_time_since_last_cut() -> None:
    rows = build_rows(4.5, cuts=[1.5, 3.0], motion=[0.1] * 5, loudness=None)
    assert [r.second for r in rows] == [0, 1, 2, 3, 4]
    assert [r.length for r in rows] == [1, 1, 1, 1, 0.5]
    assert [r.cuts for r in rows] == [0, 1, 0, 1, 0]
    # Measured at the end of each second.
    assert [r.since_cut for r in rows] == [1.0, 0.5, 1.5, 1.0, 1.5]
    assert [r.in_hook for r in rows] == [True, True, True, False, False]
    assert all(r.loudness_db is None for r in rows)


def test_small_clip_is_fast(still_then_busy: Path) -> None:
    started = time.perf_counter()
    extract_visuals(still_then_busy, probe(still_then_busy))
    assert time.perf_counter() - started < 20
