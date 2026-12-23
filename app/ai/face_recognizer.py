"""ArcFace embedding extraction (w600k_r50) with alignment and L2 normalisation."""
from __future__ import annotations

import numpy as np

from ai.face_detector import DetectedFace, model_dir


def normalize(vec: np.ndarray) -> np.ndarray:
    vec = np.asarray(vec, dtype=np.float32).reshape(-1)
    n = float(np.linalg.norm(vec))
    if n == 0.0:
        raise ValueError("Zero-norm embedding.")
    return vec / n


class FaceRecognizer:
    def __init__(self) -> None:
        from insightface.model_zoo import get_model

        path = model_dir() / "w600k_r50.onnx"
        if not path.exists():
            raise FileNotFoundError(f"{path} missing. Run: python scripts/setup_models.py")
        self._rec = get_model(str(path), providers=["CPUExecutionProvider"])

    def embed(self, image_bgr: np.ndarray, face: DetectedFace) -> np.ndarray:
        """Align the face with its 5 landmarks (done inside ArcFaceONNX.get) and
        return a unit-length float32[512] embedding."""
        from insightface.app.common import Face

        f = Face(bbox=np.array(face.bbox, dtype=np.float32), kps=face.kps, det_score=face.det_score)
        raw = self._rec.get(image_bgr, f)
        return normalize(raw)
