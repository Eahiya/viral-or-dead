import subprocess
from pathlib import Path

DECODE_TIMEOUT_SECONDS = 300


def input_args(path: Path) -> list[str]:
    """Read only MP4/MOV, and only from local files, whatever the file claims to be."""
    return ["-protocol_whitelist", "file", "-f", "mov", "-i", str(path)]


def decode(path: Path, output_args: list[str]) -> bytes:
    """Decode one stream to raw bytes."""
    command = ["ffmpeg", "-v", "error", "-nostdin", *input_args(path), *output_args, "pipe:1"]
    result = subprocess.run(  # noqa: S603  argument list, no shell
        command, capture_output=True, check=True, timeout=DECODE_TIMEOUT_SECONDS
    )
    return result.stdout
