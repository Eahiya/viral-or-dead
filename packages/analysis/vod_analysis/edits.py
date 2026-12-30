"""Edit plans: what may be changed, whether a plan is possible, and how to render it.

Every time in a plan refers to the original video, so the order of the operations does not matter.
"""

import subprocess
import tempfile
from collections.abc import Sequence
from pathlib import Path
from threading import Timer
from typing import Annotated, Literal, NamedTuple

from PIL import Image, ImageDraw, ImageFont
from pydantic import BaseModel, ConfigDict, Field

from vod_analysis.ffmpeg import input_args
from vod_analysis.frames import frame_size
from vod_analysis.probe import MIN_SECONDS, VideoInfo, frame_rate
from vod_analysis.progress import Progress

# Shorter pieces than this look like a glitch, not an edit.
MIN_PIECE_SECONDS = 0.2
RENDER_TIMEOUT_SECONDS = 600
FPS = 30
# The largest size Instagram shows.
FINAL_LONG_SIDE = 1920


class InvalidPlan(ValueError):
    """The message says which rule the plan breaks."""


class Operation(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        frozen=True,
        allow_inf_nan=False,
        # Tells the agent that it must always name the kind of an operation.
        json_schema_serialization_defaults_required=True,
    )


class Trim(Operation):
    """Keep only the part from start to end."""

    kind: Literal["trim"] = "trim"
    start: float
    end: float


class Remove(Operation):
    """Cut out the part from start to end."""

    kind: Literal["remove"] = "remove"
    start: float
    end: float


class Move(Operation):
    """Play the part from start to end just before the moment `to`. Use 0 for the opening."""

    kind: Literal["move"] = "move"
    start: float
    end: float
    to: float


class Speed(Operation):
    """Play the part from start to end faster."""

    kind: Literal["speed"] = "speed"
    start: float
    end: float
    factor: float = Field(gt=1, le=2)


class HookText(Operation):
    """Show a line of text from the first frame of the new cut."""

    kind: Literal["hook_text"] = "hook_text"
    text: str = Field(min_length=2, max_length=60)
    seconds: float = Field(default=3, ge=1, le=5)


AnyOperation = Annotated[Trim | Remove | Move | Speed | HookText, Field(discriminator="kind")]


class Piece(NamedTuple):
    """A stretch of the original video and how fast it plays."""

    start: float
    end: float
    speed: float

    @property
    def length(self) -> float:
        return (self.end - self.start) / self.speed


class Cut(NamedTuple):
    """A checked plan: the pieces in playing order, and the text on top of them."""

    pieces: tuple[Piece, ...]
    hook: HookText | None

    @property
    def duration(self) -> float:
        return sum(piece.length for piece in self.pieces)


def clock(seconds: float) -> str:
    tenths = round(seconds * 10)
    return f"{tenths // 600}:{tenths // 10 % 60:02d}.{tenths % 10}"


def describe(operation: AnyOperation) -> str:
    match operation:
        case Trim(start=start, end=end):
            return f"Keep only {clock(start)} to {clock(end)}"
        case Remove(start=start, end=end):
            return f"Remove {clock(start)} to {clock(end)}"
        case Move(start=start, end=end, to=to):
            return f"Move {clock(start)} to {clock(end)} so that it plays at {clock(to)}"
        case Speed(start=start, end=end, factor=factor):
            return f"Play {clock(start)} to {clock(end)} {factor:g} times as fast"
        case HookText(text=text, seconds=seconds):
            return f"Show “{text}” for the first {seconds:g} s"


def compile_plan(operations: Sequence[AnyOperation], duration: float) -> Cut:
    """Check a plan against a video of this length and work out what plays when."""
    if not operations:
        raise InvalidPlan("The plan has no operations.")
    hooks = [op for op in operations if isinstance(op, HookText)]
    trims = [op for op in operations if isinstance(op, Trim)]
    if len(hooks) > 1 or len(trims) > 1:
        raise InvalidPlan("Use at most one trim and one hook text.")
    if hooks and (missing := undrawable(hooks[0].text)):
        raise InvalidPlan(f"The hook text has characters that cannot be drawn: {missing}")

    timed: list[Trim | Remove | Move | Speed] = [
        op for op in operations if isinstance(op, Trim | Remove | Move | Speed)
    ]
    for op in timed:
        if not 0 <= op.start < op.end <= duration + 0.001:
            raise InvalidPlan(f"{describe(op)}: the video runs from 0 to {duration:.2f} s.")
        if op.end - op.start < MIN_PIECE_SECONDS:
            raise InvalidPlan(f"{describe(op)}: use at least {MIN_PIECE_SECONDS} s.")

    # A trim is the same as removing both ends.
    removed = [(op.start, op.end) for op in timed if isinstance(op, Remove)]
    for trim in trims:
        removed += [(a, b) for a, b in ((0.0, trim.start), (trim.end, duration)) if b > a]
    moves = [op for op in timed if isinstance(op, Move)]
    speeds = [op for op in timed if isinstance(op, Speed)]
    taken = sorted(
        [*removed, *((m.start, m.end) for m in moves), *((s.start, s.end) for s in speeds)]
    )
    for (_, end), (start, _) in zip(taken, taken[1:], strict=False):
        if start < end:
            raise InvalidPlan(f"Two operations overlap at {clock(start)}.")
    for move in moves:
        if not 0 <= move.to <= duration:
            raise InvalidPlan(f"{describe(move)}: the video runs from 0 to {duration:.2f} s.")
        if any(start < move.to < end for start, end in taken):
            raise InvalidPlan(f"{describe(move)}: that moment is inside another operation.")
        if move.to in (move.start, move.end):
            raise InvalidPlan(f"{describe(move)}: it already plays there.")

    pieces: list[Piece] = []
    edges = sorted({0.0, duration, *(t for pair in taken for t in pair), *(m.to for m in moves)})
    for since, until in zip(edges, [*edges[1:], None], strict=True):
        pieces += [Piece(m.start, m.end, 1.0) for m in moves if m.to == since]
        if until is None or any(a <= since and until <= b for a, b in removed):
            continue
        if any(m.start <= since and until <= m.end for m in moves):
            continue
        speed = next((s.factor for s in speeds if s.start <= since and until <= s.end), 1.0)
        pieces.append(Piece(since, until, speed))

    joined: list[Piece] = []
    for piece in pieces:
        if joined and joined[-1].end == piece.start and joined[-1].speed == piece.speed:
            joined[-1] = joined[-1]._replace(end=piece.end)
        else:
            joined.append(piece)
    # Rounding can leave a sliver between two operations. It is not worth a frame.
    joined = [piece for piece in joined if piece.length >= 1 / FPS]
    cut = Cut(tuple(joined), hooks[0] if hooks else None)
    if cut.duration < MIN_SECONDS:
        raise InvalidPlan(f"Only {cut.duration:.1f} s would be left. Keep at least {MIN_SECONDS}.")
    return cut


def font(size: float) -> ImageFont.FreeTypeFont:
    # Ships inside Pillow, so every computer draws the same letters.
    loaded = ImageFont.load_default(size)
    assert isinstance(loaded, ImageFont.FreeTypeFont)  # noqa: S101  given a size, it always is
    return loaded


def undrawable(text: str) -> str:
    """Characters the font has no shape for. They would come out as empty boxes."""
    face = font(40)
    empty = face.getmask("\U0010ffff")
    blank = (empty.size, bytes(empty))
    shapes = {c: face.getmask(c) for c in set(text) if not c.isspace()}
    bad = {c for c, mask in shapes.items() if (mask.size, bytes(mask)) == blank}
    bad |= {c for c in text if not c.isprintable()}
    return " ".join(sorted(c if c.isprintable() else repr(c) for c in bad))


def draw_hook(text: str, width: int, height: int) -> Image.Image:
    """White words on a dark box, high enough to stay clear of the app's own buttons."""
    face = font(height * 0.05)
    lines = [""]
    for word in text.split():
        longer = f"{lines[-1]} {word}".strip()
        if lines[-1] and face.getlength(longer) > width * 0.8:
            lines.append(word)
        else:
            lines[-1] = longer
    widest = max(face.getlength(line) for line in lines)
    if widest > width * 0.84:  # One very long word.
        face = font(height * 0.05 * width * 0.84 / widest)
    image = Image.new("RGBA", (width, height))
    draw = ImageDraw.Draw(image)
    block = "\n".join(lines)
    middle = (width / 2, height * 0.24)
    left, top, right, bottom = draw.multiline_textbbox(
        middle, block, font=face, anchor="mm", align="center"
    )
    gap = height * 0.015
    draw.rectangle((left - gap, top - gap, right + gap, bottom + gap), fill=(0, 0, 0, 215))
    draw.multiline_text(middle, block, font=face, fill="white", anchor="mm", align="center")
    return image


def render_preview(source: Path, info: VideoInfo, cut: Cut, target: Path) -> None:
    """A small, quick copy with the edit applied, good enough to measure."""
    render(source, info, cut, target, frame_size(info), FPS)


def render_final(
    source: Path, info: VideoInfo, cut: Cut, target: Path, progress: Progress = lambda _: None
) -> None:
    """The copy to keep: the original size up to 1080 by 1920, at the original frame rate."""
    scale = min(1.0, FINAL_LONG_SIDE / max(info.width, info.height))
    size = (round(info.width * scale / 2) * 2, round(info.height * scale / 2) * 2)
    render(source, info, cut, target, size, frame_rate(source), progress)


def render(
    source: Path,
    info: VideoInfo,
    cut: Cut,
    target: Path,
    size: tuple[int, int],
    fps: float,
    progress: Progress = lambda _: None,
) -> None:
    width, height = size
    inputs: list[str] = []
    chains = []
    joined = ""
    # Every piece opens the file by itself. With one shared input, a piece that moves forward would
    # make FFmpeg keep all the earlier frames in memory.
    for i, piece in enumerate(cut.pieces):
        inputs += ["-ss", f"{piece.start:.3f}", *input_args(source)]
        end = f"end={piece.end - piece.start:.3f}"
        chains.append(
            f"[{i}:v:0]trim={end},setpts=PTS/{piece.speed:g},fps={fps:g}:start_time=0,"
            f"scale={width}:{height},setsar=1,format=yuv420p[v{i}]"
        )
        joined += f"[v{i}]"
        if info.has_audio:
            # Padding covers a sound track that is shorter than the picture.
            chains.append(
                f"[{i}:a:0]aresample=async=1:first_pts=0,apad,atrim={end},"
                f"atempo={piece.speed:g}[a{i}]"
            )
            joined += f"[a{i}]"
    sound = int(info.has_audio)
    count = len(cut.pieces)
    chains.append(f"{joined}concat=n={count}:v=1:a={sound}[video]{'[sound]' * sound}")

    with tempfile.TemporaryDirectory(prefix="vod-render-") as folder:
        shown = "[video]"
        if cut.hook:
            picture = Path(folder) / "hook.png"
            draw_hook(cut.hook.text, width, height).save(picture)
            inputs += ["-i", str(picture)]
            chains.append(f"[video][{count}:v]overlay=enable='lt(t,{cut.hook.seconds:g})'[shown]")
            shown = "[shown]"
        command = [
            *("ffmpeg", "-v", "error", "-nostdin", "-y", "-progress", "pipe:1", *inputs),
            *("-filter_complex", ";".join(chains), "-map", shown),
            *(("-map", "[sound]", "-c:a", "aac", "-b:a", "160k") if sound else ()),
            *("-c:v", "libx264", "-preset", "veryfast", "-crf", "18", "-t", f"{cut.duration:.3f}"),
            # Browsers can start playing before the whole file has arrived.
            *("-movflags", "+faststart", "-f", "mp4", str(target)),
        ]
        run_with_progress(command, cut.duration, Path(folder) / "errors.txt", progress)


def run_with_progress(command: list[str], seconds: float, errors: Path, progress: Progress) -> None:
    with (
        errors.open("w") as log,
        subprocess.Popen(  # noqa: S603  argument list, no shell
            command, stdout=subprocess.PIPE, stderr=log, text=True
        ) as process,
    ):
        assert process.stdout is not None  # noqa: S101  always set with stdout=PIPE
        # A timer, because reading the output below would wait for ever if FFmpeg hangs.
        timer = Timer(RENDER_TIMEOUT_SECONDS, process.kill)
        timer.start()
        try:
            for line in process.stdout:
                name, _, value = line.strip().partition("=")
                if name == "out_time_us" and value.isdigit():
                    progress(min(1.0, int(value) / 1e6 / seconds))
            process.wait()
        except BaseException:  # The caller stopped early, for example because of a delete.
            process.kill()
            raise
        finally:
            timer.cancel()
    if process.returncode != 0:
        raise subprocess.CalledProcessError(
            process.returncode, "ffmpeg", stderr=errors.read_text()[-2000:]
        )
