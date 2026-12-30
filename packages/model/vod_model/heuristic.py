"""Stage A: transparent weighted rules. Every number lives in heuristic.toml."""

import statistics
import tomllib
from collections.abc import Sequence
from functools import lru_cache
from importlib.resources import files

from pydantic import BaseModel

from vod_analysis import Features, SecondFeatures
from vod_analysis.timeline import second_lengths
from vod_model.hazard import average_watch_time, retention_curve
from vod_model.schema import (
    Calibration,
    CurvePoint,
    Drop,
    Evidence,
    Prediction,
    SignalName,
    Verdict,
)

SOURCE = "Heuristic estimate"
MAX_DROPS = 3
# Seconds this close together are one moment.
DROP_SPACING = 2
AUDIBLE_DB = -60.0


class SignalRule(BaseModel):
    weight: float
    starts: float
    full: float

    def strength(self, value: float) -> float:
        return min(1.0, max(0.0, (value - self.starts) / (self.full - self.starts)))


class VerdictLimits(BaseModel):
    viral: float
    survives: float


class HeuristicConfig(BaseModel):
    version: str
    base: float
    opening: list[float]
    hook_multiplier: float
    speech_relief: float
    max_hazard: float
    band_low_factor: float
    band_high_factor: float
    min_reported_loss: float
    verdict: VerdictLimits
    signals: dict[SignalName, SignalRule]


@lru_cache
def load_config() -> HeuristicConfig:
    text = files("vod_model").joinpath("heuristic.toml").read_text(encoding="utf-8")
    return HeuristicConfig.model_validate(tomllib.loads(text))


def usual_loudness(rows: Sequence[SecondFeatures]) -> float | None:
    audible = [r.loudness_db for r in rows if r.loudness_db is not None]
    audible = [level for level in audible if level > AUDIBLE_DB]
    return statistics.median(audible) if audible else None


def clock(seconds: float) -> str:
    return f"{int(seconds // 60)}:{int(seconds % 60):02d}"


def describe_silence(row: SecondFeatures, features: Features) -> str:
    """Say when the message does arrive, if it is still to come."""
    coming = [
        (time, f"the first {what} comes at {clock(time)}")
        for time, what in (
            (features.first_text_at, "on-screen text"),
            (features.first_word_at, "spoken word"),
        )
        if time is not None
    ]
    if coming and min(coming)[0] >= row.second + row.length:
        return f"Nothing said or written yet; {min(coming)[1]}"
    said = "Little" if row.speech_share else "Nothing"
    return f"{said} said and no text on screen"


def measure(
    row: SecondFeatures, features: Features, usual_db: float | None
) -> dict[SignalName, tuple[float, str]]:
    """The value each rule looks at, with the wording shown as evidence."""
    values: dict[SignalName, tuple[float, str]] = {
        "static_shot": (row.since_cut, f"No cut for {row.since_cut:.1f} s"),
        "low_motion": (
            row.motion,
            f"Little movement: the picture changes {row.motion:.1%} between frames",
        ),
    }
    if row.loudness_db is not None:
        if usual_db is None:
            values["quiet"] = (float("inf"), "The audio track is silent")
        else:
            gap = usual_db - row.loudness_db
            values["quiet"] = (gap, f"Sound is {gap:.0f} dB below its usual level")
    if row.speech_share is not None and not row.text_present:
        values["no_message"] = (1 - row.speech_share, describe_silence(row, features))
    return values


class Assessment(BaseModel):
    """What the rules say about one second."""

    expected: float
    """The chance of leaving that every video has at this point."""
    added: float
    """What the weak signals add to that."""
    hazard: float
    evidence: list[Evidence]
    """The signals that raise the hazard above that, strongest first."""


def opening_hazard(second: int) -> float:
    opening = load_config().opening
    return opening[second] if second < len(opening) else 0.0


def expected_hazard(second: int, calibration: Calibration | None = None) -> float:
    config = load_config()
    base, opening = (calibration.base, calibration.opening) if calibration else (1.0, 1.0)
    return min(config.max_hazard, base * config.base + opening * opening_hazard(second))


def assess(features: Features, calibration: Calibration | None = None) -> list[Assessment]:
    config = load_config()
    signals = calibration.signals if calibration else 1.0
    usual_db = usual_loudness(features.seconds)
    assessments = []
    for row in features.seconds:
        multiplier = config.hook_multiplier if row.in_hook else 1.0
        found: list[tuple[float, Evidence]] = []
        for signal, (value, wording) in measure(row, features, usual_db).items():
            rule = config.signals[signal]
            added = signals * rule.weight * rule.strength(value) * multiplier
            if signal in ("static_shot", "low_motion"):
                added *= 1 - config.speech_relief * (row.speech_share or 0.0)
            if added > 0:
                found.append((added, Evidence(signal=signal, measured=wording)))
        found.sort(key=lambda item: item[0], reverse=True)
        expected = expected_hazard(row.second, calibration)
        total = sum(added for added, _ in found)
        assessments.append(
            Assessment(
                expected=expected,
                added=total,
                hazard=min(config.max_hazard, expected + total),
                evidence=[e for _, e in found],
            )
        )
    return assessments


def flawless_score(duration: float, calibration: Calibration | None = None) -> float:
    """The score of a video this long with no weak moment. Shorter videos always score higher."""
    lengths = second_lengths(duration)
    curve = retention_curve([expected_hazard(s, calibration) for s in range(len(lengths))], lengths)
    return average_watch_time(curve, lengths) / sum(lengths)


def predict(features: Features, calibration: Calibration | None = None) -> Prediction:
    config = load_config()
    rows = features.seconds
    assessments = assess(features, calibration)
    expected = [a.expected for a in assessments]
    hazards = [a.hazard for a in assessments]
    evidence = [a.evidence for a in assessments]

    lengths = [r.length for r in rows]
    curve = retention_curve(hazards, lengths)
    low = retention_curve([min(1.0, h * config.band_high_factor) for h in hazards], lengths)
    high = retention_curve([h * config.band_low_factor for h in hazards], lengths)

    times = [0.0]
    for length in lengths:
        times.append(times[-1] + length)
    points = [
        CurvePoint(time=round(t, 3), retention=round(r, 4), low=round(lo, 4), high=round(hi, 4))
        for t, r, lo, hi in zip(times, curve, low, high, strict=True)
    ]

    # Compare with what this second would have lost anyway, so the opening does not always win.
    lost = [
        curve[i] * ((1 - expected[i]) ** lengths[i] - (1 - hazards[i]) ** lengths[i])
        for i in range(len(rows))
    ]
    watched = average_watch_time(curve, lengths)
    score = watched / sum(lengths)
    return Prediction(
        source=f"Trained model v{calibration.version}" if calibration else SOURCE,
        calibration=calibration,
        config_version=config.version,
        points=points,
        average_watch=round(watched, 2),
        average_watch_low=round(average_watch_time(low, lengths), 2),
        average_watch_high=round(average_watch_time(high, lengths), 2),
        score=round(score, 4),
        verdict=judge(score, config.verdict),
        drops=pick_drops(lost, evidence, config.min_reported_loss),
    )


def judge(score: float, limits: VerdictLimits) -> Verdict:
    if score >= limits.viral:
        return "viral"
    return "survives" if score >= limits.survives else "dead"


def pick_drops(
    lost: Sequence[float], evidence: Sequence[list[Evidence]], minimum: float
) -> list[Drop]:
    drops: list[Drop] = []
    for second in sorted(range(len(lost)), key=lambda s: lost[s], reverse=True):
        if lost[second] < minimum or len(drops) == MAX_DROPS:
            break
        if all(abs(second - d.second) > DROP_SPACING for d in drops):
            drops.append(
                Drop(second=second, lost=round(lost[second], 4), evidence=evidence[second])
            )
    return drops
