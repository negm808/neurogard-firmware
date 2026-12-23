"""Camera-independent pipeline: BGR image -> faces -> embeddings -> matches.
A future camera only has to supply BGR frames to `analyze`."""
from __future__ import annotations

import logging
from dataclasses import dataclass

import numpy as np

from ai.face_detector import DetectedFace, FaceDetector
from ai.face_matcher import MatchResult, match
from ai.face_recognizer import FaceRecognizer

log = logging.getLogger(__name__)


@dataclass
class FaceAnalysis:
    face: DetectedFace
    embedding: np.ndarray | None      # None if quality too poor to embed
    match: MatchResult | None


class RecognitionPipeline:
    def __init__(self) -> None:
        self.detector = FaceDetector()
        self.recognizer = FaceRecognizer()

    def analyze(self, image_bgr: np.ndarray, gallery: dict[int, np.ndarray] | None = None,
                skip_poor_quality: bool = True) -> list[FaceAnalysis]:
        results: list[FaceAnalysis] = []
        for face in self.detector.detect(image_bgr):
            if skip_poor_quality and not face.usable:
                results.append(FaceAnalysis(face, None, None))   # reported, never guessed
                continue
            emb = self.recognizer.embed(image_bgr, face)
            m = match(emb, gallery) if gallery is not None else None
            results.append(FaceAnalysis(face, emb, m))
        return results
