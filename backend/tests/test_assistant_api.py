"""Tests for the additive /api/v1/assistant routes (Flutter API).

They exercise the REAL app modules (people/memories/reminders managers, InsightFace pipeline,
VoiceAssistant) against a temporary SQLite database — the real app/data is never touched."""
import sys
from datetime import datetime, timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

APP_DIR = Path(__file__).resolve().parents[2] / "app"
sys.path.append(str(APP_DIR))     # after backend/, so `app` stays the backend package

import database.db as app_db  # noqa: E402

from app.config import Settings  # noqa: E402
from app.database import Database  # noqa: E402
from app.main import create_app  # noqa: E402

ADMIN = {"X-Admin-Token": "admin-token"}


@pytest.fixture()
def client(tmp_path):
    app_db.init_db(":memory:")
    s = Settings(database_path=tmp_path / "b.sqlite3", device_token="dev-token", admin_token="admin-token")
    return TestClient(create_app(s, Database(s.database_path)))


def test_requires_admin_token(client):
    assert client.get("/api/v1/assistant/people").status_code == 401
    assert client.get("/api/v1/assistant/people", headers={"X-Admin-Token": "nope"}).status_code == 401


def test_existing_routes_unchanged(client):
    assert client.get("/health").json()["status"] == "ok"
    assert client.get("/api/v1/devices", headers=ADMIN).json() == {"devices": []}


def test_people_crud(client):
    r = client.post("/api/v1/assistant/people", headers=ADMIN, json={"name": "سارة", "relationship": "Daughter"})
    assert r.status_code == 201
    p = r.json()
    assert p["relationship_ar"] == "بنتك" and p["face_count"] == 0 and p["photo_url"] is None
    pid = p["id"]
    r = client.put(f"/api/v1/assistant/people/{pid}", headers=ADMIN, json={"description": "بتزورك كل جمعة"})
    assert r.json()["description"] == "بتزورك كل جمعة"
    assert [x["name"] for x in client.get("/api/v1/assistant/people", headers=ADMIN).json()["people"]] == ["سارة"]
    assert client.get(f"/api/v1/assistant/people/{pid}/photo", headers=ADMIN).status_code == 404
    assert client.delete(f"/api/v1/assistant/people/{pid}", headers=ADMIN).json() == {"deleted": True}
    assert client.get(f"/api/v1/assistant/people/{pid}", headers=ADMIN).status_code == 404
    assert client.post("/api/v1/assistant/people", headers=ADMIN, json={"name": ""}).status_code == 422


def test_memories_crud_search_and_verified(client):
    pid = client.post("/api/v1/assistant/people", headers=ADMIN, json={"name": "أحمد", "relationship": "Son"}).json()["id"]
    a = client.post("/api/v1/assistant/memories", headers=ADMIN,
                    json={"title": "الجمعة", "content": "أحمد بيزورك كل جمعة", "person_id": pid, "verified": True}).json()
    client.post("/api/v1/assistant/memories", headers=ADMIN, json={"content": "رحلة إسكندرية", "verified": False})
    assert a["person_name"] == "أحمد"
    assert len(client.get("/api/v1/assistant/memories", headers=ADMIN).json()["memories"]) == 2
    v = client.get("/api/v1/assistant/memories?verified_only=true", headers=ADMIN).json()["memories"]
    assert [m["id"] for m in v] == [a["id"]]
    found = client.get("/api/v1/assistant/memories", headers=ADMIN, params={"q": "اسكندريه"}).json()["memories"]
    assert len(found) == 1 and "إسكندرية" in found[0]["content"]          # Arabic-normalised search
    upd = client.put(f"/api/v1/assistant/memories/{a['id']}", headers=ADMIN, json={"verified": False, "clear_person": True}).json()
    assert upd["verified"] is False and upd["person_id"] is None
    assert client.delete(f"/api/v1/assistant/memories/{a['id']}", headers=ADMIN).status_code == 200
    assert client.delete(f"/api/v1/assistant/memories/{a['id']}", headers=ADMIN).status_code == 404
    assert client.post("/api/v1/assistant/memories", headers=ADMIN, json={"content": "x", "person_id": 999}).status_code == 422


def test_reminders_crud_kind_and_today(client):
    soon = (datetime.now() + timedelta(minutes=30)).replace(second=0, microsecond=0)
    if soon.date() != datetime.now().date():
        soon = datetime.now().replace(hour=23, minute=59, second=0, microsecond=0)
    r = client.post("/api/v1/assistant/reminders", headers=ADMIN, json={
        "title": "دوا الضغط", "scheduled_time": soon.isoformat(), "recurrence": "daily",
        "kind": "Medication", "description": "بعد الأكل", "voice_message": "يا حاج، معاد دوا الضغط"}).json()
    assert r["kind"] == "Medication" and r["description"] == "بعد الأكل" and r["recurrence"] == "daily"
    listed = client.get("/api/v1/assistant/reminders", headers=ADMIN).json()
    assert "Medication" in listed["kinds"] and listed["recurrences"] == ["once", "daily", "weekly"]
    today = client.get("/api/v1/assistant/reminders/today", headers=ADMIN).json()["reminders"]
    assert any(t["id"] == r["id"] and t["done"] is False for t in today)
    upd = client.put(f"/api/v1/assistant/reminders/{r['id']}", headers=ADMIN, json={"kind": "Appointment", "enabled": False}).json()
    assert upd["kind"] == "Appointment" and upd["description"] == "بعد الأكل" and upd["enabled"] is False
    assert client.post("/api/v1/assistant/reminders", headers=ADMIN, json={
        "title": "x", "scheduled_time": soon.isoformat(), "recurrence": "hourly"}).status_code == 422
    assert client.delete(f"/api/v1/assistant/reminders/{r['id']}", headers=ADMIN).json() == {"deleted": True}


def test_help_creates_existing_alert(client):
    r = client.post("/api/v1/assistant/help", headers=ADMIN, json={}).json()
    assert r["alert_created"] is True and "بعت تنبيه" in r["reply_text"]
    alerts = client.get("/api/v1/alerts", headers=ADMIN).json()["alerts"]
    assert alerts and alerts[0]["category"] == "help_request"
    summary = client.get("/api/v1/assistant/summary", headers=ADMIN).json()
    assert summary["open_alerts"] == 1 and summary["recent_activity"][0]["kind"] == "help"


def test_hardware_reports_only_real_data(client):
    h = client.get("/api/v1/assistant/hardware", headers=ADMIN).json()
    assert h["backend"]["ok"] is True and h["pico_devices"] == [] and h["gps"] is None and h["sensors"] is None
    assert "configured" in h["camera"]


def test_upload_validation(client):
    pid = client.post("/api/v1/assistant/people", headers=ADMIN, json={"name": "x"}).json()["id"]
    r = client.post("/api/v1/assistant/face/recognize", headers=ADMIN, files={"image": ("a.jpg", b"not an image", "image/jpeg")})
    assert r.status_code == 415
    r = client.post(f"/api/v1/assistant/people/{pid}/photos", headers=ADMIN,
                    files=[("images", ("a.jpg", b"garbage", "image/jpeg"))]).json()
    assert r["saved"] == 0 and r["results"][0]["status"] == "unreadable"
    assert client.get("/api/v1/assistant/audio/..%2F..%2Fsecret.wav", headers=ADMIN).status_code == 404


def _insightface_image(name):
    try:
        from insightface.data import get_image
        return get_image(name)
    except Exception:
        return None


@pytest.mark.skipif(_insightface_image("t1") is None, reason="InsightFace sample images unavailable")
def test_enroll_and_recognize_real_photo(client):
    """Real InsightFace models on the library's own sample group photo (6 faces)."""
    import cv2
    img = _insightface_image("t1")
    ok, jpg = cv2.imencode(".jpg", img)
    pid = client.post("/api/v1/assistant/people", headers=ADMIN, json={"name": "سارة", "relationship": "Daughter"}).json()["id"]
    r = client.post(f"/api/v1/assistant/people/{pid}/photos", headers=ADMIN,
                    files=[("images", ("g.jpg", jpg.tobytes(), "image/jpeg"))]).json()
    assert r["results"][0]["status"] == "multiple_faces"                       # must choose a face
    r = client.post(f"/api/v1/assistant/people/{pid}/photos", headers=ADMIN, data={"face_index": "0"},
                    files=[("images", ("g.jpg", jpg.tobytes(), "image/jpeg"))]).json()
    assert r["saved"] == 1 and r["person"]["face_count"] == 1
    assert client.get(f"/api/v1/assistant/people/{pid}/photo", headers=ADMIN).headers["content-type"] == "image/jpeg"
    rec = client.post("/api/v1/assistant/face/recognize", headers=ADMIN,
                      files={"image": ("g.jpg", jpg.tobytes(), "image/jpeg")}).json()
    known = [f for f in rec["faces"] if f.get("person")]
    assert len(rec["faces"]) >= 2 and len(known) == 1 and known[0]["person"]["name"] == "سارة"
    assert rec["best"]["person"]["id"] == pid and rec["message"].startswith("دي سارة")
    others = [f for f in rec["faces"] if not f.get("person")]
    assert all(f["status"] in {"unknown", "ambiguous", "unclear"} for f in others)  # never guessed


def test_due_reminder_is_announced_and_alerted(client, monkeypatch):
    """What the backend now does for each due reminder (scheduler moved here from Streamlit):
    speak it on the configured output and create a 'reminder' alert for the phone app."""
    from audio import audio_manager
    from reminders import reminder_manager as rm
    from reminders.scheduler import ReminderScheduler
    spoken = []
    monkeypatch.setattr(audio_manager.AudioManager, "speak", lambda self, text, **k: spoken.append(text))
    rid = rm.add_reminder("دوا", datetime.now() - timedelta(minutes=1), voice_message="يا حاج، معاد الدوا")
    sched = ReminderScheduler(on_fire=client.app.state.assistant_router.announce)
    assert sched.tick() == [rid]
    assert spoken == ["يا حاج، معاد الدوا"]
    alerts = client.get("/api/v1/alerts", headers=ADMIN).json()["alerts"]
    assert alerts[0]["category"] == "reminder" and alerts[0]["message"] == "يا حاج، معاد الدوا"
    assert sched.tick() == []                                    # never announced twice
    assert client.app.state.reminder_scheduler is False          # disabled in tests via REMINDER_SCHEDULER=0


def test_pronunciation_editor(client, tmp_path, monkeypatch):
    from audio import arabic_text as at
    path = tmp_path / "pron.tsv"
    monkeypatch.setattr(at, "user_lexicon_path", lambda: path)
    client.post("/api/v1/assistant/people", headers=ADMIN, json={"name": "سارة", "relationship": "Daughter"})
    listed = client.get("/api/v1/assistant/pronunciation", headers=ADMIN).json()
    assert listed["entries"] == [] and listed["names_missing_tashkeel"] == ["سارة"]
    prev = client.post("/api/v1/assistant/pronunciation/preview", headers=ADMIN, json={"text": "دي سارة", "speak": False}).json()
    assert prev["missing"] == ["سارة"]
    r = client.post("/api/v1/assistant/pronunciation", headers=ADMIN, json={"word": "سارة", "vocalized": "سَارَة"})
    assert r.status_code == 201
    assert client.post("/api/v1/assistant/pronunciation", headers=ADMIN, json={"word": "سارة", "vocalized": "سلمى"}).status_code == 422
    prev = client.post("/api/v1/assistant/pronunciation/preview", headers=ADMIN, json={"text": "دي سارة", "speak": False}).json()
    assert prev["missing"] == [] and prev["tashkeel"].endswith("سَارَة")
    assert client.get("/api/v1/assistant/pronunciation", headers=ADMIN).json()["names_missing_tashkeel"] == []
    assert client.delete("/api/v1/assistant/pronunciation/سارة", headers=ADMIN).json() == {"deleted": True}
