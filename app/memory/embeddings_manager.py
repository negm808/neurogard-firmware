"""Persistence of face embeddings and gallery loading."""
from __future__ import annotations

import numpy as np

from database.db import session_scope
from database.models import FaceEmbedding

DIM = 512


def to_blob(emb: np.ndarray) -> bytes:
    arr = np.asarray(emb, dtype=np.float32).reshape(-1)
    if arr.shape[0] != DIM:
        raise ValueError(f"Embedding must have {DIM} dims, got {arr.shape[0]}.")
    return arr.tobytes()


def from_blob(blob: bytes) -> np.ndarray:
    return np.frombuffer(blob, dtype=np.float32).copy()


def add_embedding(person_id: int, emb: np.ndarray, image_path: str | None = None) -> int:
    with session_scope() as s:
        row = FaceEmbedding(person_id=person_id, embedding=to_blob(emb), image_path=image_path)
        s.add(row)
        s.flush()
        return row.id


def count_for_person(person_id: int) -> int:
    with session_scope() as s:
        return s.query(FaceEmbedding).filter_by(person_id=person_id).count()


def load_gallery() -> dict[int, np.ndarray]:
    """person_id -> (N, 512) array. Embeddings stay inside the backend."""
    gallery: dict[int, list[np.ndarray]] = {}
    with session_scope() as s:
        for row in s.query(FaceEmbedding).all():
            gallery.setdefault(row.person_id, []).append(from_blob(row.embedding))
    return {pid: np.vstack(v) for pid, v in gallery.items()}
