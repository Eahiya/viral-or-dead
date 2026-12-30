"""Made-up measurements and simulations, so that these tests need no video."""

from collections.abc import Callable, Sequence
from pathlib import Path

import pytest

from vod_agent.schema import Simulation
from vod_agent.toolbox import Case, Toolbox
from vod_analysis import VideoInfo
from vod_analysis.audio import Audio
from vod_analysis.edits import AnyOperation, Cut
from vod_analysis.faces import Faces
from vod_analysis.features import build_features
from vod_analysis.speech import Speech, Word
from vod_analysis.text import ScreenText, TextLine, TextSample
from vod_analysis.timeline import second_count
from vod_analysis.visuals import Visuals
from vod_model import predict

Gains = Callable[[Sequence[AnyOperation]], float]


def make_case(
    duration: float = 12,
    words: Sequence[tuple[float, float]] = (),
    texts: dict[int, str] | None = None,
    still: Sequence[int] = (),
    quiet: Sequence[int] = (),
    path: Path = Path("unused.mp4"),
) -> Case:
    """A lively video with a cut every second, except where something is said to be wrong."""
    seconds = range(second_count(duration))
    cuts = [float(s) for s in seconds if s > 0 and s not in still]
    speech = Speech(language="en", words=[Word(start=a, end=b, text="word") for a, b in words])
    text = ScreenText(
        samples=[
            TextSample(
                time=s, lines=[TextLine(text=texts[s], area=0.1)] if texts and s in texts else []
            )
            for s in seconds
        ]
    )
    info = VideoInfo(duration=duration, width=360, height=640, has_audio=True)
    features = build_features(
        info,
        Visuals(
            cuts=cuts,
            motion=[0.0 if s in still else 0.1 for s in seconds],
            brightness=[0.5 for _ in seconds],
            contrast=[0.2 for _ in seconds],
            loop_similarity=0,
        ),
        Audio(loudness=[-60.0 if s in quiet else -20.0 for s in seconds], beat=[1] * len(seconds)),
        speech,
        text,
        Faces(samples=[]),
    )
    return Case(path, info, features, predict(features), cuts, speech, text)


def talking(*spans: tuple[int, int]) -> list[tuple[float, float]]:
    return [(float(s), float(s + 1)) for a, b in spans for s in range(a, b)]


def pretend_gains(monkeypatch: pytest.MonkeyPatch, gains: Gains) -> None:
    """Replace the slow simulation with chosen gains."""

    def simulate(self: Toolbox, operations: list[AnyOperation], cut: Cut) -> Simulation:
        gain = gains(operations)
        return Simulation(
            operations=operations,
            duration=cut.duration,
            score=self.case.prediction.score + gain,
            average_watch=1,
            from_length=0,
            gain=gain,
        )

    monkeypatch.setattr(Toolbox, "simulate", simulate)
