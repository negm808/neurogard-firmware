"""Enrollment rules (memory/enrollment.py, used by the HTTP API / phone app) with REAL images
(derived from InsightFace's sample photo), the real detector/embedder and a real temp DB.
Ported from the former Streamlit UI test; same scenarios, same expectations."""
import cv2
import numpy as np
import pytest

from config.settings import SETTINGS
from memory import embeddings_manager as em
from memory import memory_manager as mm
from memory import people_manager as pm


@pytest.fixture(scope="module")
def pipe():
    from ai.recognition_pipeline import RecognitionPipeline
    try:
        return RecognitionPipeline()
    except FileNotFoundError as exc:
        pytest.skip(f"face models missing: {exc}")


@pytest.fixture(scope="module")
def imgs(pipe):
    from insightface.data import get_image
    img = get_image("t1")
    faces = pipe.detector.detect(img)

    def crop(i, pad=1.2):
        x1, y1, x2, y2 = faces[i].bbox
        w, h_ = x2 - x1, y2 - y1
        return img[max(0, int(y1 - h_ * pad / 2)):int(y2 + h_ * pad / 2), max(0, int(x1 - w * pad / 2)):int(x2 + w * pad / 2)]

    out = {}
    for i in range(2):
        out[f"p{i}a"] = crop(i)
        out[f"p{i}b"] = cv2.convertScaleAbs(cv2.flip(crop(i), 1), alpha=0.75, beta=-10)
    out["blur"] = cv2.GaussianBlur(crop(0), (0, 0), 6)
    out["tiny"] = cv2.resize(crop(0), (0, 0), fx=0.25, fy=0.25)
    out["blank"] = np.full((300, 300, 3), 127, np.uint8)
    out["group"] = img
    return out


@pytest.fixture(autouse=True)
def isolate(tmp_path, fresh_db):
    object.__setattr__(SETTINGS, "faces_dir", tmp_path / "faces")


def enroll(pipe, pid, img, **kw):
    from memory.enrollment import enroll_image
    return enroll_image(pipe, pid, img, **kw)


def test_bad_images_are_rejected(pipe, imgs):
    pid = pm.add_person("Ahmed", "Son")
    assert enroll(pipe, pid, imgs["blank"]).status == "no_face"
    blur = enroll(pipe, pid, imgs["blur"])
    assert blur.status == "poor_quality" and "blurry" in blur.quality_issues
    tiny = enroll(pipe, pid, imgs["tiny"])
    assert tiny.status == "poor_quality" and "face too small" in tiny.quality_issues
    assert em.count_for_person(pid) == 0


def test_group_photo_requires_explicit_face_choice(pipe, imgs):
    pid = pm.add_person("Ahmed", "Son")
    r = enroll(pipe, pid, imgs["group"])
    assert r.status == "multiple_faces" and r.faces_found >= 2 and em.count_for_person(pid) == 0
    assert enroll(pipe, pid, imgs["group"], face_index=0).saved


def test_enroll_then_recognise_and_reject_unknown(pipe, imgs):
    a, b = pm.add_person("Ahmed", "Son", "Ahmed is your oldest son."), pm.add_person("Mona", "Daughter")
    mm.add_memory("Visits", "Ahmed visits every Friday.", a, True)
    mm.add_memory("Unchecked", "Ahmed lives in Paris.", a, False)
    for k in ("p0a", "p0b"):
        assert enroll(pipe, a, imgs[k]).saved
    for k in ("p1a", "p1b"):
        assert enroll(pipe, b, imgs[k]).saved
    assert em.count_for_person(a) == 2 and em.count_for_person(b) == 2
    assert len(list((SETTINGS.faces_dir / str(a)).glob("*.jpg"))) == 2     # crops stored, not full photos

    results = pipe.analyze(imgs["group"], gallery=em.load_gallery())
    known = [r.match.person_id for r in results if r.match and r.match.is_known]
    unknown = [r for r in results if r.match and not r.match.is_known]
    assert sorted(known) == sorted([a, b]) and len(unknown) == 4           # 4 non-enrolled people rejected
    msg = mm.build_person_message(a, max_memories=5)
    assert "Friday" in msg and "Paris" not in msg                           # unverified memory never used


def test_identical_photo_not_registered_twice(pipe, imgs):
    pid = pm.add_person("Ahmed", "Son")
    assert enroll(pipe, pid, imgs["p0a"]).saved
    assert enroll(pipe, pid, imgs["p0a"]).status == "duplicate" and em.count_for_person(pid) == 1


def test_similar_to_other_person_needs_confirmation(pipe, imgs):
    a, b = pm.add_person("Ahmed"), pm.add_person("Mona")
    assert enroll(pipe, b, imgs["p1a"]).saved
    r = enroll(pipe, a, imgs["p1b"])
    assert r.status == "similar_to_other" and r.similar_person_id == b and em.count_for_person(a) == 0
    assert enroll(pipe, a, imgs["p1b"], allow_similar=True).saved           # caregiver confirmed


def test_delete_person_removes_data_and_files(pipe, imgs):
    a = pm.add_person("Ahmed", "Son")
    assert enroll(pipe, a, imgs["p0a"]).saved
    folder = SETTINGS.faces_dir / str(a)
    assert any(folder.glob("*.jpg"))
    pm.delete_person(a)
    assert not any(folder.glob("*.jpg")) and em.count_for_person(a) == 0
