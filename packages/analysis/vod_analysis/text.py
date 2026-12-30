from functools import lru_cache
from pathlib import Path

import cv2
import numpy as np
from pydantic import BaseModel
from rapidocr import RapidOCR
from rapidocr.utils.output import RapidOCROutput

from vod_analysis.frames import Frame, frame_size, sample_frames, sample_times
from vod_analysis.probe import VideoInfo
from vod_analysis.progress import Progress, ignore

MIN_SCORE = 0.6
MIN_CHARACTERS = 2
# Smaller than this share of the frame height is a watermark or part of the scene.
MIN_HEIGHT = 0.012
# Reading text is slow, so a frame that has barely changed keeps the previous result.
SAME_FRAME = 0.002


class TextLine(BaseModel):
    text: str
    area: float
    """Share of the frame covered by this line."""


class TextSample(BaseModel):
    time: float
    lines: list[TextLine]


class ScreenText(BaseModel):
    samples: list[TextSample]


@lru_cache
def load_reader() -> RapidOCR:
    return RapidOCR(
        params={
            "Global.log_level": "error",
            "Global.use_cls": False,
            "Det.limit_type": "max",
            "Det.limit_side_len": 640,
        }
    )


def read_lines(frame: Frame) -> list[TextLine]:
    result = load_reader()(frame)
    assert isinstance(result, RapidOCROutput)  # noqa: S101  what a full read returns
    if result.boxes is None or result.txts is None or result.scores is None:
        return []
    height, width = frame.shape[:2]
    lines = []
    for box, text, score in zip(result.boxes, result.txts, result.scores, strict=True):
        points = np.asarray(box, dtype=np.float32)
        box_height = float(np.linalg.norm(points[3] - points[0]))
        if (
            score >= MIN_SCORE
            and len(text.strip()) >= MIN_CHARACTERS
            and box_height >= MIN_HEIGHT * height
        ):
            area = float(cv2.contourArea(points)) / (width * height)
            lines.append(TextLine(text=text.strip(), area=round(area, 4)))
    return lines


def extract_text(path: Path, info: VideoInfo, progress: Progress = ignore) -> ScreenText:
    total = len(sample_times(info.duration))
    width, height = frame_size(info)
    thumbnail = (max(1, width // 4), max(1, height // 4))
    samples: list[TextSample] = []
    read: Frame | None = None
    for time, frame in sample_frames(path, info):
        small = cv2.resize(frame, thumbnail, interpolation=cv2.INTER_AREA)
        if read is not None and cv2.absdiff(small, read).mean() / 255 < SAME_FRAME:
            lines = samples[-1].lines
        else:
            lines = read_lines(frame)
            read = np.asarray(small, np.uint8)
        samples.append(TextSample(time=time, lines=lines))
        progress(len(samples) / total)
    return ScreenText(samples=samples)
