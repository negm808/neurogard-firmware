"""Enroll a person from live ESP32-CAM snapshots (same quality rules as the Face Enrollment page).

    python scripts/enroll_from_camera.py --name "سارة" --relationship Son --shots 8
    python scripts/enroll_from_camera.py --test                 # recognise only, no enrollment

Only frames with exactly ONE usable face are used (no blur / too small / low confidence);
near-duplicate shots are skipped; only the face crop is saved. The person must agree to
having their face stored locally. Ask them to turn their head slightly between shots.
"""
import argparse
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import cv2  # noqa: E402

from ai.esp32_camera import ESP32Camera  # noqa: E402
from ai.face_matcher import match  # noqa: E402
from ai.recognition_pipeline import RecognitionPipeline  # noqa: E402
from config.camera_settings import CameraSettings  # noqa: E402
from config.settings import SETTINGS  # noqa: E402
from database.db import init_db  # noqa: E402
from memory import embeddings_manager as em  # noqa: E402
from memory import people_manager as pm  # noqa: E402


def find_or_create(name: str, relationship: str) -> int:
    for p in pm.list_people():
        if p.name == name:
            print(f"Using existing person #{p.id} {p.name} ({p.relationship_})")
            return p.id
    pid = pm.add_person(name, relationship)
    print(f"Created person #{pid} {name} ({relationship})")
    return pid


def enroll(cam, pipe, pid: int, name: str, shots: int, interval: float) -> int:
    gallery = em.load_gallery()
    others = {k: v for k, v in gallery.items() if k != pid}
    own = gallery.get(pid)
    out_dir = SETTINGS.faces_dir / str(pid)
    out_dir.mkdir(parents=True, exist_ok=True)
    saved = 0
    for i in range(shots):
        img = cam.read_snapshot()
        if img is None:
            print(f"shot {i + 1}: no frame ({cam.last_error})")
            time.sleep(interval)
            continue
        faces = pipe.detector.detect(img)
        if len(faces) != 1:
            print(f"shot {i + 1}: {len(faces)} faces — need exactly one, skipped")
        elif not faces[0].usable:
            print(f"shot {i + 1}: poor quality ({', '.join(faces[0].quality_issues)}), skipped")
        else:
            face = faces[0]
            emb = pipe.recognizer.embed(img, face)
            if own is not None and float((own @ emb).max()) >= 0.97:
                print(f"shot {i + 1}: nearly identical to a saved shot, skipped (move a little)")
            else:
                other = match(emb, others)
                if other.similarity is not None and other.similarity >= SETTINGS.match_threshold:
                    print(f"shot {i + 1}: WARNING looks similar to another enrolled person "
                          f"(score {other.similarity:.2f}) — skipped to be safe")
                else:
                    x1, y1, x2, y2 = face.bbox
                    crop = out_dir / f"{int(time.time() * 1000)}.jpg"
                    cv2.imwrite(str(crop), img[y1:y2, x1:x2])
                    em.add_embedding(pid, emb, str(crop))
                    own = emb[None, :] if own is None else __import__("numpy").vstack([own, emb])
                    saved += 1
                    print(f"shot {i + 1}: saved (detector score {face.det_score:.2f})")
        time.sleep(interval)
    print(f"Enrolled {saved} new face image(s) for {name}; total now {em.count_for_person(pid)}.")
    return saved


def test(cam, pipe, rounds: int) -> None:
    names = {p.id: p.name for p in pm.list_people()}
    gallery = em.load_gallery()
    for i in range(rounds):
        img = cam.read_snapshot()
        if img is None:
            print(f"test {i + 1}: no frame ({cam.last_error})")
            continue
        res = pipe.analyze(img, gallery=gallery)
        out = []
        for r in res:
            if r.match is None:
                out.append("poor quality")
            elif r.match.is_known:
                out.append(f"{names.get(r.match.person_id)} (similarity {r.match.similarity:.2f})")
            else:
                sim = "—" if r.match.similarity is None else f"{r.match.similarity:.2f}"
                out.append(f"{r.match.status.value} (best {sim})")
        print(f"test {i + 1}: {len(res)} face(s): {out}")
        time.sleep(1)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--name")
    ap.add_argument("--relationship", default="")
    ap.add_argument("--shots", type=int, default=8)
    ap.add_argument("--interval", type=float, default=1.5)
    ap.add_argument("--test", action="store_true", help="only run recognition")
    ap.add_argument("--test-rounds", type=int, default=5)
    a = ap.parse_args()
    init_db()
    cam = ESP32Camera(CameraSettings.from_env())
    ok, msg = cam.test_connection()
    if not ok:
        sys.exit(f"Camera not reachable: {msg}")
    pipe = RecognitionPipeline()
    if not a.test:
        if not a.name:
            sys.exit("--name is required for enrollment")
        pid = find_or_create(a.name, a.relationship)
        enroll(cam, pipe, pid, a.name, a.shots, a.interval)
    test(cam, pipe, a.test_rounds)
    cam.close()
