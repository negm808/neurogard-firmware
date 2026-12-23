"""Face-enrollment rules shared by non-Streamlit frontends (HTTP API, camera script).

Same rules as the Streamlit "Face Enrollment" page (ui/enrollment_page.py, left untouched):
- the image must contain a face; with several faces the caller must say which one (face_index);
- the chosen face must pass the quality gate (confidence, size, sharpness);
- a near-identical photo of the same person (similarity >= 0.97) is skipped;
- a face that resembles ANOTHER enrolled person (>= match threshold) is not saved unless the
  caregiver explicitly confirms (allow_similar=True) — Streamlit shows the same warning.
Only the face crop is stored, never the full photo.
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field

import cv2
import numpy as np

from ai.face_matcher import match
from config.settings import SETTINGS
from memory import embeddings_manager as em

DUPLICATE_SIMILARITY = 0.97


@dataclass
class EnrollmentResult:
    status: str                      # saved | no_face | multiple_faces | poor_quality | duplicate | similar_to_other
    message: str
    faces_found: int = 0
    quality_issues: list[str] = field(default_factory=list)
    similar_person_id: int | None = None
    similarity: float | None = None
    embedding_id: int | None = None

    @property
    def saved(self) -> bool:
        return self.status == "saved"


def enroll_image(pipeline, person_id: int, image_bgr: np.ndarray, face_index: int | None = None,
                 allow_similar: bool = False) -> EnrollmentResult:
    faces = pipeline.detector.detect(image_bgr)
    if not faces:
        return EnrollmentResult("no_face", "No face detected — image rejected.")
    if len(faces) > 1 and face_index is None:
        return EnrollmentResult("multiple_faces", "Several faces found; choose which one is this person.",
                                faces_found=len(faces))
    idx = 0 if face_index is None else face_index
    if not 0 <= idx < len(faces):
        return EnrollmentResult("multiple_faces", "face_index is out of range.", faces_found=len(faces))
    face = faces[idx]
    if not face.usable:
        return EnrollmentResult("poor_quality", "Poor quality: " + ", ".join(face.quality_issues),
                                faces_found=len(faces), quality_issues=list(face.quality_issues))
    emb = pipeline.recognizer.embed(image_bgr, face)
    gallery = em.load_gallery()
    own = gallery.get(person_id)
    if own is not None and float((own @ emb).max()) >= DUPLICATE_SIMILARITY:
        return EnrollmentResult("duplicate", "Essentially identical to a photo already registered — skipped.",
                                faces_found=len(faces))
    other = match(emb, {k: v for k, v in gallery.items() if k != person_id})
    if (other.similarity is not None and other.similarity >= SETTINGS.match_threshold
            and not allow_similar):
        best_other = max(((k, float((v @ emb).max())) for k, v in gallery.items() if k != person_id),
                         key=lambda t: t[1], default=(None, None))
        return EnrollmentResult("similar_to_other",
                                "This face looks similar to another registered person. Confirm to save anyway.",
                                faces_found=len(faces), similar_person_id=best_other[0],
                                similarity=round(other.similarity, 3))
    out_dir = SETTINGS.faces_dir / str(person_id)
    out_dir.mkdir(parents=True, exist_ok=True)
    x1, y1, x2, y2 = face.bbox
    crop_path = out_dir / f"{int(time.time() * 1000)}.jpg"
    cv2.imwrite(str(crop_path), image_bgr[y1:y2, x1:x2])          # crop only, not the full photo
    eid = em.add_embedding(person_id, emb, str(crop_path))
    return EnrollmentResult("saved", "Saved.", faces_found=len(faces), embedding_id=eid)
