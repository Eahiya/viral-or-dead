from pathlib import Path
from typing import Any

import pytest

from vod_analysis import InvalidVideo, VideoInfo, probe
from vod_analysis.audio import Audio, extract_audio
from vod_analysis.faces import Faces, FaceSample, extract_faces
from vod_analysis.features import build_features
from vod_analysis.frames import sample_times
from vod_analysis.pipeline import STEPS, measure
from vod_analysis.speech import Speech, Word, extract_speech, load_model
from vod_analysis.text import ScreenText, TextLine, TextSample, extract_text
from vod_analysis.visuals import Visuals, extract_visuals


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


def test_loudness_and_beats_track_silence_and_sound(still_then_busy: Path) -> None:
    audio = extract_audio(still_then_busy, probe(still_then_busy))
    assert audio is not None
    assert len(audio.loudness) == len(audio.beat) == 6
    assert max(audio.loudness[:3]) < -60
    assert min(audio.loudness[3:]) > -30
    assert audio.beat[0] == 0
    assert max(audio.beat[2:4]) > 1


def test_audio_shorter_than_video_is_padded_with_silence(short_audio: Path) -> None:
    audio = extract_audio(short_audio, probe(short_audio))
    assert audio is not None
    assert len(audio.loudness) == 5
    assert audio.loudness[4] < -60


def test_no_audio_track_is_unknown_not_silent(no_audio: Path) -> None:
    assert extract_audio(no_audio, probe(no_audio)) is None
    assert extract_speech(no_audio, probe(no_audio)) is None


@pytest.mark.parametrize("duration", [3.0, 4.3, 4.8, 90.0])
def test_every_second_is_sampled_and_the_hook_twice(duration: float) -> None:
    times = sample_times(duration)
    assert times == sorted(set(times))
    assert times[:6] == [0, 0.5, 1, 1.5, 2, 2.5]
    assert times[-1] < duration
    assert {int(t) for t in times} == set(range(int(-(-duration // 1))))


def test_text_is_read_and_timed(text_and_face: Path) -> None:
    text = extract_text(text_and_face, probe(text_and_face))
    seen = [(s.time, [line.text for line in s.lines]) for s in text.samples]
    assert [t for t, lines in seen if lines] == [2.0, 2.5, 3.5, 4.5]
    assert "STOP SCROLLING" in seen[4][1][0]


def test_a_face_is_found_only_where_it_is(text_and_face: Path) -> None:
    faces = extract_faces(text_and_face, probe(text_and_face))
    assert [s.time for s in faces.samples if s.largest > 0] == [5.5, 6.5, 7.5]
    assert 0.05 < faces.samples[-1].largest < 0.3


def test_a_video_without_text_or_faces_finds_none(still_then_busy: Path) -> None:
    faces = extract_faces(still_then_busy, probe(still_then_busy))
    assert all(s.largest == 0 for s in faces.samples)
    text = extract_text(still_then_busy, probe(still_then_busy))
    assert all(s.lines == [] for s in text.samples if s.time < 3)


def test_progress_only_moves_forward(text_and_face: Path) -> None:
    seen: list[float] = []
    extract_faces(text_and_face, probe(text_and_face), seen.append)
    assert seen == sorted(seen)
    assert seen[-1] == 1


def plain(count: int, cuts: list[float]) -> Visuals:
    flat = [0.1] * count
    return Visuals(cuts=cuts, motion=flat, brightness=flat, contrast=flat, loop_similarity=0)


def test_features_line_up_by_second() -> None:
    info = VideoInfo(duration=4.5, width=9, height=16, has_audio=True)
    line = TextLine(text="hello", area=0.1)
    features = build_features(
        info,
        plain(5, [1.5, 3.0]),
        Audio(loudness=[-20, -30, -30, -10, -10], beat=[0] * 5),
        Speech(
            language="en",
            words=[Word(start=1.5, end=2.5, text="go"), Word(start=2.5, end=2.6, text="on")],
        ),
        ScreenText(
            samples=[TextSample(time=0, lines=[]), TextSample(time=2.5, lines=[line, line])]
        ),
        Faces(samples=[FaceSample(time=0, largest=0), FaceSample(time=3.5, largest=0.4)]),
    )
    rows = features.seconds
    assert [r.length for r in rows] == [1, 1, 1, 1, 0.5]
    assert [r.cuts for r in rows] == [0, 1, 0, 1, 0]
    # Measured at the end of each second.
    assert [r.since_cut for r in rows] == [1.0, 0.5, 1.5, 1.0, 1.5]
    assert [r.in_hook for r in rows] == [True, True, True, False, False]
    assert [r.speech_share for r in rows] == [0, 0.5, 0.6, 0, 0]
    assert [r.words for r in rows] == [0, 0, 2, 0, 0]
    assert [r.text_characters for r in rows] == [0, 0, 10, 0, 0]
    assert [r.face_present for r in rows] == [False, False, False, True, False]
    assert [r.loudness_change_db for r in rows] == [0, -10, 0, 20, 0]
    assert (features.first_word_at, features.first_text_at) == (1.5, 2.5)


def test_without_audio_sound_and_speech_are_unknown() -> None:
    info = VideoInfo(duration=3, width=9, height=16, has_audio=False)
    features = build_features(
        info, plain(3, []), None, None, ScreenText(samples=[]), Faces(samples=[])
    )
    assert features.first_word_at is None
    for row in features.seconds:
        assert (row.words, row.speech_share, row.loudness_db, row.beat) == (None,) * 4


class MemoryCache:
    def __init__(self) -> None:
        self.data: dict[tuple[str, str], dict[str, Any]] = {}

    def get(self, step: str, version: str) -> dict[str, Any] | None:
        return self.data.get((step, version))

    def put(self, step: str, version: str, data: dict[str, Any]) -> None:
        self.data[(step, version)] = data


def test_a_second_run_repeats_nothing(no_audio: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    cache = MemoryCache()
    info = probe(no_audio)
    first = measure(no_audio, info, cache, lambda *_: None)
    assert len(cache.data) == len(STEPS)

    def explode(*_: object) -> None:
        raise AssertionError("A finished step ran again")

    for step in STEPS.values():
        monkeypatch.setattr(step, "run", explode)
    assert measure(no_audio, info, cache, lambda *_: None) == first


@pytest.fixture(scope="session")
def whisper() -> None:
    try:
        load_model()
    except Exception as error:  # No network and no local copy.
        pytest.skip(f"The Whisper model is not available: {type(error).__name__}")


def test_speech_is_transcribed_with_times(whisper: None, spoken: Path) -> None:
    speech = extract_speech(spoken, probe(spoken))
    assert speech is not None
    assert speech.language == "en"
    assert "discipline" in " ".join(w.text for w in speech.words).lower()
    assert 1.7 < speech.words[0].start < 2.6


def test_silence_and_tones_give_no_invented_words(whisper: None, still_then_busy: Path) -> None:
    speech = extract_speech(still_then_busy, probe(still_then_busy))
    assert speech is not None
    assert speech.words == []
