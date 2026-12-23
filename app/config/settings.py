"""Centralised application settings."""
from __future__ import annotations

import logging
import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")
load_dotenv(BASE_DIR.parent / ".env")   # project root .env (shared with backend/)


def _float(name: str, default: float) -> float:
    try:
        return float(os.getenv(name, default))
    except ValueError:
        return default


@dataclass(frozen=True)
class Settings:
    base_dir: Path = BASE_DIR
    db_path: Path = BASE_DIR / "data" / "database" / "assistant.db"
    faces_dir: Path = BASE_DIR / "data" / "faces"
    audio_dir: Path = BASE_DIR / "data" / "audio"

    # --- Face recognition -------------------------------------------------
    # IMPORTANT: these values are STARTING POINTS, not validated numbers.
    # Cosine similarity is NOT a probability. They must be evaluated on
    # real images of the actual people enrolled (see README, "Evaluation").
    model_pack: str = "buffalo_l"
    det_size: int = 640
    min_det_score: float = 0.60     # detector confidence for a usable face
    min_face_px: int = 60           # shortest bbox side, pixels
    min_sharpness: float = 40.0     # variance of Laplacian on the face crop
    match_threshold: float = _float("FACE_MATCH_THRESHOLD", 0.40)
    ambiguity_margin: float = _float("FACE_AMBIGUITY_MARGIN", 0.05)


SETTINGS = Settings()


def setup_logging() -> None:
    logging.basicConfig(
        level=os.getenv("LOG_LEVEL", "INFO"),
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    # Never log embeddings or image contents; keep logs minimal.


for _d in (SETTINGS.db_path.parent, SETTINGS.faces_dir, SETTINGS.audio_dir):
    _d.mkdir(parents=True, exist_ok=True)
