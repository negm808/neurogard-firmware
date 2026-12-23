"""Unit tests for matching logic (math only) + real-image tests using InsightFace's
bundled sample photo (6 real, different people). No recognition result is faked."""
import cv2
import numpy as np
import pytest

from ai.face_matcher import MatchStatus, cosine_similarity, match


def unit(v):
    v = np.asarray(v, dtype=np.float32)
    return v / np.linalg.norm(v)


def rand_unit(seed, dim=512):
    return unit(np.random.default_rng(seed).normal(size=dim))


def test_cosine_identity_and_orthogonal():
    a = rand_unit(1)
    assert cosine_similarity(a, a) == pytest.approx(1.0, abs=1e-5)
    assert cosine_similarity(np.array([1, 0]), np.array([0, 1])) == pytest.approx(0.0)


def test_empty_gallery_is_unknown():
    r = match(rand_unit(1), {})
    assert r.status is MatchStatus.UNKNOWN and r.person_id is None


def test_known_match_uses_best_of_multiple_embeddings():
    target = rand_unit(1)
    noisy = unit(target + 0.1 * rand_unit(2))
    gallery = {1: np.vstack([rand_unit(10), noisy]), 2: np.vstack([rand_unit(20)])}
    r = match(target, gallery, threshold=0.4, margin=0.05)
    assert r.is_known and r.person_id == 1


def test_below_threshold_is_unknown():
    r = match(rand_unit(1), {1: rand_unit(2)[None, :]}, threshold=0.4)
    assert r.status is MatchStatus.UNKNOWN and r.reason == "below threshold"


def test_ambiguous_when_two_people_close():
    q = rand_unit(1)
    gallery = {1: unit(q + 0.05 * rand_unit(2))[None, :], 2: unit(q + 0.05 * rand_unit(3))[None, :]}
    r = match(q, gallery, threshold=0.4, margin=0.5)
    assert r.status is MatchStatus.AMBIGUOUS and r.person_id is None


@pytest.fixture(scope="module")
def pipeline():
    from ai.recognition_pipeline import RecognitionPipeline
    return RecognitionPipeline()


@pytest.fixture(scope="module")
def sample():
    from insightface.data import get_image
    return get_image("t1")


def test_real_image_detects_multiple_faces(pipeline, sample):
    res = pipeline.analyze(sample)
    assert len(res) == 6
    assert all(r.embedding is not None and abs(np.linalg.norm(r.embedding) - 1) < 1e-4 for r in res)


def test_real_image_no_face(pipeline):
    assert pipeline.analyze(np.full((300, 300, 3), 127, np.uint8)) == []


def test_real_image_enrol_and_recognise_with_unknown_rejection(pipeline, sample):
    res = pipeline.analyze(sample)
    people = {i + 1: res[i].embedding[None, :] for i in range(3)}   # enrol 3 of 6 people
    altered = cv2.convertScaleAbs(cv2.flip(sample, 1), alpha=0.8, beta=-5)
    out = pipeline.analyze(altered, gallery=people)
    known = [o for o in out if o.match.is_known]
    unknown = [o for o in out if not o.match.is_known]
    assert len(known) == 3 and len(unknown) == 3          # the 3 non-enrolled are rejected
    assert {o.match.person_id for o in known} == {1, 2, 3}
