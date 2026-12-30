"""Runs the measuring steps in order, reusing every result that is already stored."""

from collections.abc import Callable
from pathlib import Path
from typing import Any, Literal, Protocol, cast

from pydantic import BaseModel

from vod_analysis import audio, faces, speech, text, visuals
from vod_analysis.features import Features, build_features
from vod_analysis.probe import VideoInfo
from vod_analysis.progress import Progress

StepName = Literal["visuals", "audio", "faces", "text", "speech"]


class Step(BaseModel):
    version: str
    """Change this when a step would give a different result, so stored results are not reused."""
    result: type[BaseModel]
    run: Callable[[Path, VideoInfo, Progress], BaseModel | None]


STEPS: dict[StepName, Step] = {
    "visuals": Step(version="1", result=visuals.Visuals, run=visuals.extract_visuals),
    "audio": Step(version="1", result=audio.Audio, run=audio.extract_audio),
    "faces": Step(version="1", result=faces.Faces, run=faces.extract_faces),
    "text": Step(version="1", result=text.ScreenText, run=text.extract_text),
    "speech": Step(
        version=f"2-{Path(speech.MODEL).name}", result=speech.Speech, run=speech.extract_speech
    ),
}


class Cache(Protocol):
    def get(self, step: str, version: str) -> dict[str, Any] | None: ...

    def put(self, step: str, version: str, data: dict[str, Any]) -> None: ...


def measure(
    path: Path, info: VideoInfo, cache: Cache, on_progress: Callable[[StepName, float], None]
) -> Features:
    results: dict[StepName, BaseModel | None] = {}
    for name, step in STEPS.items():
        on_progress(name, 0)
        stored = cache.get(name, step.version)
        if stored is None:

            def report(share: float, name: StepName = name) -> None:
                on_progress(name, share)

            result = step.run(path, info, report)
            # The wrapper tells "measured, and there was nothing" apart from "not measured".
            stored = {"result": None if result is None else result.model_dump()}
            cache.put(name, step.version, stored)
        value = stored["result"]
        results[name] = None if value is None else step.result.model_validate(value)
    return build_features(
        info,
        cast(visuals.Visuals, results["visuals"]),
        cast(audio.Audio | None, results["audio"]),
        cast(speech.Speech | None, results["speech"]),
        cast(text.ScreenText, results["text"]),
        cast(faces.Faces, results["faces"]),
    )
