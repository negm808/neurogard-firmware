"""SCRFD face detection (InsightFace buffalo_l, det_10g.onnx) with quality checks."""
from __future__ import annotations

import logging
import os
from dataclasses import dataclass, field
from pathlib import Path

import cv2
import numpy as np

from config.settings import SETTINGS

log = logging.getLogger(__name__)


def model_dir() -> Path:
    return Path(os.path.expanduser("~/.insightface/models")) / SETTINGS.model_pack


@dataclass
class DetectedFace:
    bbox: tuple[int, int, int, int]       # x1, y1, x2, y2
    det_score: float
    kps: np.ndarray                       # (5, 2) landmarks used for alignment
    quality_issues: list[str] = field(default_factory=list)

    @property
    def usable(self) -> bool:
        return not self.quality_issues


class FaceDetector:
    def __init__(self) -> None:
        from insightface.model_zoo import get_model

        path = model_dir() / "det_10g.onnx"
        if not path.exists():
            raise FileNotFoundError(f"{path} missing. Run: python scripts/setup_models.py")
        self._det = get_model(str(path), providers=["CPUExecutionProvider"])
        self._det.prepare(ctx_id=-1, input_size=(SETTINGS.det_size, SETTINGS.det_size),
                          det_thresh=0.35)  # low raw threshold; quality gate applied below

    def detect(self, image_bgr: np.ndarray) -> list[DetectedFace]:
        """Detect all faces. Returns [] when none are found (never raises for no-face)."""
        if image_bgr is None or image_bgr.ndim != 3 or image_bgr.size == 0:
            raise ValueError("Expected a non-empty BGR image.")
        bboxes, kpss = self._det.detect(image_bgr, max_num=0, metric="default")
        faces: list[DetectedFace] = []
        h, w = image_bgr.shape[:2]
        for i in range(len(bboxes)):
            x1, y1, x2, y2, score = bboxes[i]
            box = (max(0, int(x1)), max(0, int(y1)), min(w, int(x2)), min(h, int(y2)))
            faces.append(DetectedFace(box, float(score), kpss[i].astype(np.float32),
                                      self._quality(image_bgr, box, float(score))))
        faces.sort(key=lambda f: (f.bbox[2] - f.bbox[0]) * (f.bbox[3] - f.bbox[1]), reverse=True)
        return faces

    @staticmethod
    def _quality(img: np.ndarray, box: tuple[int, int, int, int], score: float) -> list[str]:
        issues: list[str] = []
        x1, y1, x2, y2 = box
        if score < SETTINGS.min_det_score:
            issues.append(f"low detection confidence ({score:.2f})")
        if min(x2 - x1, y2 - y1) < SETTINGS.min_face_px:
            issues.append("face too small")
        crop = img[y1:y2, x1:x2]
        if crop.size:
            gray = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY)
            gray = cv2.resize(gray, (112, 112))  # compare sharpness at a fixed scale
            if cv2.Laplacian(gray, cv2.CV_64F).var() < SETTINGS.min_sharpness:
                issues.append("blurry")
        return issues
