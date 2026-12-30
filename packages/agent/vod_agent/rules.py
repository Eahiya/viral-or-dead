"""Fixes without an AI model: a few fixed ideas, tried in order and tested like any other edit."""

from collections.abc import Iterator
from typing import NamedTuple

from vod_agent.schema import FixDraft, Report
from vod_agent.toolbox import (
    MAX_SIMULATIONS,
    MIN_GAIN,
    Case,
    EditPlan,
    Submission,
    TimeRange,
    Toolbox,
    ToolError,
    short_clock,
)
from vod_analysis.edits import (
    AnyOperation,
    HookText,
    InvalidPlan,
    Remove,
    Speed,
    clock,
    compile_plan,
)
from vod_model import Drop, assess

SOURCE = "Rule-based"
# Leave this much air around words, so that a cut does not clip them.
MARGIN = 0.15
MIN_REMOVED = 0.5
# Taking out or speeding up more than this share is a new video, not a fix.
MAX_SHARE = 1 / 3
MAX_FAST_SECONDS = 6
FASTER = 1.5
TALKING = 0.2
# About four words, which can be read at a glance. Longer text needs its time on screen.
GLANCE_CHARACTERS = 20
# Text that appears this close to the first spoken word is a caption, not a hook.
CAPTION_SECONDS = 1.0


class Idea(NamedTuple):
    cause: str
    change: str
    operations: list[AnyOperation]


class Gap(NamedTuple):
    """A stretch with nothing said and nothing written."""

    start: float
    end: float


def gaps(case: Case) -> list[Gap]:
    samples = case.text.samples
    ends = [s.time for s in samples[1:]] + [case.info.duration]
    busy = [(s.time, end) for s, end in zip(samples, ends, strict=True) if s.lines]
    if case.speech:
        busy += [(w.start, w.end) for w in case.speech.words]
    found = []
    reached = 0.0
    for start, end in [*sorted(busy), (case.info.duration, case.info.duration)]:
        if start > reached:
            found.append(Gap(reached, start))
        reached = max(reached, end)
    return found


def gap_at(case: Case, second: int) -> Gap | None:
    """The silent stretch that fills most of this second."""

    def shared(gap: Gap) -> float:
        return min(gap.end, second + 1) - max(gap.start, second)

    best = max(gaps(case), key=shared, default=None)
    return best if best and shared(best) > 0 else None


def message_ideas(case: Case, drop: Drop) -> Iterator[Idea]:
    gap = gap_at(case, drop.second)
    if gap is None:
        return
    duration = case.info.duration
    first_text = next((s for s in case.text.samples if s.lines), None)
    if gap.start == 0 and first_text and first_text.time == gap.end:
        words = " ".join(line.text for line in first_text.lines)
        spoken = case.features.first_word_at
        caption = spoken is not None and spoken < gap.end + CAPTION_SECONDS
        if " " in words and len(words) <= 60 and not caption:
            yield Idea(
                f"Nothing is said or written until {short_clock(gap.end)}.",
                f"Show your own text “{words}” from the first frame.",
                [HookText(text=words, seconds=min(5, max(1, gap.end)))],
            )
    start = gap.start + (MARGIN if gap.start > 0 else 0)
    end = gap.end - (MARGIN if gap.end < duration else 0)
    if MIN_REMOVED <= end - start <= duration * MAX_SHARE:
        change = (
            f"Start at {clock(end)}, just before the first words."
            if start == 0
            else f"End at {clock(start)}, just after the last words."
            if end == duration
            else f"Cut the gap from {clock(start)} to {clock(end)}."
        )
        yield Idea(
            f"Nothing is said or written for {gap.end - gap.start:.1f} s.",
            change,
            [Remove(start=round(start, 2), end=round(end, 2))],
        )


def picture_ideas(case: Case, drop: Drop) -> Iterator[Idea]:
    """Speed up a dull stretch, but never while someone talks or there is much to read."""
    weak = [
        any(e.signal in ("static_shot", "low_motion") for e in a.evidence)
        and (row.speech_share or 0) < TALKING
        and row.text_characters <= GLANCE_CHARACTERS
        for a, row in zip(assess(case.features), case.features.seconds, strict=True)
    ]
    if not weak[drop.second]:
        return
    start = end = drop.second
    while start > 0 and weak[start - 1] and start > drop.second - 1:
        start -= 1
    longest = min(MAX_FAST_SECONDS, case.info.duration * MAX_SHARE)
    while end < len(weak) and weak[end] and end - start < longest:
        end += 1
    stop = min(float(end), case.info.duration)
    yield Idea(
        "The picture barely changes and nobody is talking.",
        f"Play {short_clock(start)} to {short_clock(stop)} {FASTER:g} times as fast.",
        [Speed(start=start, end=round(stop, 2), factor=FASTER)],
    )


def advice(drop: Drop) -> Idea:
    """What to do when no edit helps. This cannot be tested, and the report says so."""
    at = short_clock(drop.second)
    match drop.evidence[0].signal:
        case "quiet":
            return Idea("The sound falls away here.", f"Bring the sound up at {at}.", [])
        case "no_message":
            return Idea(
                "There are no words to follow here.", f"Say or write something at {at}.", []
            )
        case "static_shot":
            return Idea(
                "The same shot has been on screen for a while.",
                f"Cut to another shot, or move closer, at {at}.",
                [],
            )
        case "low_motion":
            return Idea(
                "The picture is almost still here.", f"Use a shot with movement at {at}.", []
            )


def covers(operations: list[AnyOperation], second: int) -> bool:
    return any(
        not isinstance(op, HookText) and op.start < second + 1 and op.end > second
        for op in operations
    )


def run_rules(toolbox: Toolbox) -> Report:
    """Add one tested edit at a time, and keep it only if the prediction improves again."""
    case = toolbox.case
    toolbox.get_retention_prediction()
    drops = case.prediction.drops
    if drops:
        toolbox.get_transcript(TimeRange(start=0, end=case.info.duration))

    kept: list[AnyOperation] = []
    gain = 0.0
    fixes: list[FixDraft] = []
    for drop in drops:
        if covers(kept, drop.second):
            continue  # An edit that was already kept deals with this moment.
        chosen = advice(drop)
        ideas: list[Idea] = []
        if any(e.signal == "no_message" for e in drop.evidence):
            ideas += message_ideas(case, drop)
        ideas += picture_ideas(case, drop)
        for idea in ideas:
            plan = [*kept, *idea.operations]
            try:
                compile_plan(plan, case.info.duration)
            except InvalidPlan:
                continue
            if len(toolbox.simulations) == MAX_SIMULATIONS:
                break
            try:
                result = toolbox.simulate_edit(EditPlan(operations=plan))
            except ToolError:
                continue
            if result.gain - gain >= MIN_GAIN:
                chosen, kept, gain = idea, plan, result.gain
                break
        fixes.append(FixDraft(second=drop.second, **chosen._asdict()))

    # Tested edits first. Each group keeps the order of the drops, biggest first.
    fixes.sort(key=lambda fix: not fix.operations)
    return toolbox.submit_report(Submission(fixes=fixes), SOURCE)
