"""Cosine-similarity matching with Unknown / Ambiguous rejection.

Similarity is a score, NOT a probability. Thresholds in config/settings.py are
unvalidated starting values that must be tuned on real enrolled data.
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum

import numpy as np

from config.settings import SETTINGS


class MatchStatus(str, Enum):
    KNOWN = "known"
    UNKNOWN = "unknown"
    AMBIGUOUS = "ambiguous"   # two different people score too closely -> treated as Unknown


@dataclass
class MatchResult:
    status: MatchStatus
    person_id: int | None
    similarity: float | None          # best per-person cosine similarity (None if empty gallery)
    runner_up_similarity: float | None = None
    reason: str = ""

    @property
    def is_known(self) -> bool:
        return self.status is MatchStatus.KNOWN


def cosine_similarity(a: np.ndarray, b: np.ndarray) -> float:
    a = np.asarray(a, dtype=np.float32).reshape(-1)
    b = np.asarray(b, dtype=np.float32).reshape(-1)
    return float(np.dot(a, b) / (np.linalg.norm(a) * np.linalg.norm(b)))


def match(query: np.ndarray, gallery: dict[int, np.ndarray],
          threshold: float | None = None, margin: float | None = None) -> MatchResult:
    """gallery: person_id -> array (N, 512) of unit-norm embeddings.
    A person's score is the max similarity over their embeddings."""
    threshold = SETTINGS.match_threshold if threshold is None else threshold
    margin = SETTINGS.ambiguity_margin if margin is None else margin
    if not gallery:
        return MatchResult(MatchStatus.UNKNOWN, None, None, reason="no registered people")

    q = np.asarray(query, dtype=np.float32).reshape(-1)
    q = q / np.linalg.norm(q)
    scores: list[tuple[float, int]] = []
    for pid, embs in gallery.items():
        embs = np.atleast_2d(np.asarray(embs, dtype=np.float32))
        if embs.size == 0:
            continue
        embs = embs / np.linalg.norm(embs, axis=1, keepdims=True)
        scores.append((float(np.max(embs @ q)), pid))
    if not scores:
        return MatchResult(MatchStatus.UNKNOWN, None, None, reason="no embeddings stored")

    scores.sort(reverse=True)
    best, pid = scores[0]
    runner = scores[1][0] if len(scores) > 1 else None
    if best < threshold:
        return MatchResult(MatchStatus.UNKNOWN, None, best, runner, "below threshold")
    if runner is not None and (best - runner) < margin:
        return MatchResult(MatchStatus.AMBIGUOUS, None, best, runner,
                           "two people scored too closely")
    return MatchResult(MatchStatus.KNOWN, pid, best, runner)
