from pathlib import Path

import cv2
from pydantic import BaseModel

from vod_analysis.frames import frame_size, sample_frames, sample_times
from vod_analysis.probe import VideoInfo
from vod_analysis.progress import Progress, ignore

MODEL = Path(__file__).parent / "models" / "yunet.onnx"
MIN_SCORE = 0.75


class FaceSample(BaseModel):
    time: float
    largest: float
    """Height of the largest face as a share of the frame height. 0 when there is no face."""


class Faces(BaseModel):
    samples: list[FaceSample]


def extract_faces(path: Path, info: VideoInfo, progress: Progress = ignore) -> Faces:
    width, height = frame_size(info)
    detector = cv2.FaceDetectorYN.create(str(MODEL), "", (width, height), MIN_SCORE)
    total = len(sample_times(info.duration))
    samples = []
    for time, frame in sample_frames(path, info):
        _, found = detector.detect(frame)
        largest = 0.0 if found is None else max(float(face[3]) for face in found) / height
        samples.append(FaceSample(time=time, largest=round(min(1.0, largest), 3)))
        progress(len(samples) / total)
    return Faces(samples=samples)
