"""Additive HTTP API that exposes the EXISTING assistant modules in ../app to mobile clients.

Backward compatible: no existing backend route changes. Business logic and AI are imported
from app/ (people, memories, reminders, InsightFace recognition, HuBERT STT, KemeTone TTS,
ESP32-CAM client); nothing is re-implemented here. Every route needs X-Admin-Token.

Since the Streamlit frontend was retired (2026-11-29) this backend also runs the reminder
scheduler (reminders/scheduler.py): due reminders are spoken with KemeTone on the configured
output (AUDIO_OUTPUT = host | pico | none) and raised as "reminder" alerts for the phone app.
Disable with REMINDER_SCHEDULER=0 (tests do). Pico/GPS status comes from the Wi-Fi telemetry
tables this backend already stores; the Pico USB serial port is not used.
"""
from __future__ import annotations

import asyncio
import json
import logging
import re
import sys
import threading
import time
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

log = logging.getLogger(__name__)

APP_DIR = Path(__file__).resolve().parents[2] / "app"       # <project>/app (Streamlit app modules)
MAX_UPLOAD_BYTES = 12 * 1024 * 1024
AUDIO_NAME = re.compile(r"^[A-Za-z0-9_\-]{4,80}\.wav$")
REMINDER_KINDS = ["Medication", "Appointment", "Meal", "Water", "Daily activity", "Family visit"]  # = Streamlit
OUTPUTS = {"phone", "speaker", "bracelet", "none"}   # "bracelet" = old name of "speaker" (Pico W), kept for old app installs


# ---------------------------------------------------------------- request bodies
class PersonIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    relationship: str = Field(default="", max_length=60)
    description: str = ""
    announcement: str = ""


class PersonPatch(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    relationship: str | None = Field(default=None, max_length=60)
    description: str | None = None
    announcement: str | None = None


class MemoryIn(BaseModel):
    title: str = Field(default="", max_length=200)
    content: str = Field(min_length=1)
    person_id: int | None = None
    verified: bool = False


class MemoryPatch(BaseModel):
    title: str | None = Field(default=None, max_length=200)
    content: str | None = None
    person_id: int | None = None
    verified: bool | None = None
    clear_person: bool = False


class ReminderIn(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    scheduled_time: datetime
    recurrence: str = "once"
    kind: str = ""
    description: str = ""
    voice_message: str = ""
    enabled: bool = True


class ReminderPatch(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=200)
    scheduled_time: datetime | None = None
    recurrence: str | None = None
    kind: str | None = None
    description: str | None = None
    voice_message: str | None = None
    enabled: bool | None = None


class TextTurnIn(BaseModel):
    text: str = Field(min_length=1, max_length=500)
    output: str = "phone"            # phone | speaker (Pico W) | none; "bracelet" = old alias


class PronunciationIn(BaseModel):
    word: str = Field(min_length=1, max_length=60)
    vocalized: str = Field(min_length=1, max_length=80)


class PreviewIn(BaseModel):
    text: str = Field(min_length=1, max_length=500)
    speak: bool = True


class HelpIn(BaseModel):
    message: str = Field(default="", max_length=300)


# ---------------------------------------------------------------- the core (lazy, process-wide)
class AssistantCore:
    """Imports app/ modules on first use and keeps heavy objects (models) loaded once."""

    def __init__(self, notify: Callable[[str, str], bool]):
        self._lock = threading.RLock()
        self._ready = False
        self._error = ""
        self._pipeline = None
        self._assistant = None
        self.notify = notify                       # (category, message) -> alert created?

    def ensure(self):
        with self._lock:
            if self._ready:
                return
            try:
                # APPEND (never prepend): app/ contains app.py (the Streamlit script), which
                # must not shadow this backend's own `app` package.
                if str(APP_DIR) not in sys.path:
                    sys.path.append(str(APP_DIR))
                import database.db as app_db
                if app_db._engine is None:                 # tests may have opened a temp DB already
                    app_db.init_db()                       # same SQLite file as Streamlit
                self._ready, self._error = True, ""
            except Exception as exc:                       # pragma: no cover - environment problem
                self._error = f"{type(exc).__name__}: {exc}"
                log.exception("Assistant core unavailable")
                raise HTTPException(503, f"Assistant core unavailable: {self._error}") from exc

    @property
    def pipeline(self):
        self.ensure()
        with self._lock:
            if self._pipeline is None:
                from ai.recognition_pipeline import RecognitionPipeline
                try:
                    self._pipeline = RecognitionPipeline()
                except FileNotFoundError as exc:
                    raise HTTPException(503, f"Face models missing: {exc}") from exc
            return self._pipeline

    def camera(self, timeout: float | None = None):
        self.ensure()
        from ai.esp32_camera import ESP32Camera
        from config.camera_settings import CameraSettings
        s = CameraSettings.from_env()
        if timeout is not None:
            s.timeout = min(s.timeout, timeout)
        return ESP32Camera(s)

    @property
    def assistant(self):
        self.ensure()
        with self._lock:
            if self._assistant is None:
                from assistant.voice_assistant import VoiceAssistant, recognize_largest_known
                from audio.audio_manager import AudioManager
                from memory.embeddings_manager import load_gallery

                def frame():
                    cam = self.camera(timeout=5)
                    try:
                        return cam.read_snapshot()
                    finally:
                        cam.close()

                def recognizer(img):
                    return recognize_largest_known(self.pipeline, load_gallery)(img)

                self._assistant = VoiceAssistant(
                    speaker=AudioManager(cooldown_s=0, output="none"),   # make the WAV; phone plays it
                    frame_provider=frame, recognizer=recognizer,
                    notify_caregiver=lambda msg: self.notify("help_request", msg))
            return self._assistant

    def status(self) -> dict[str, Any]:
        out = {"core": self._ready, "error": self._error or None, "face_models_loaded": self._pipeline is not None}
        if self._ready:
            # Cheap: never import torch/kokoro/transformers just to answer a status call
            # (that took >20 s cold and timed out the phone's connection test).
            stt_mod = sys.modules.get("audio.stt_engine")
            tts_mod = sys.modules.get("audio.kemetone_tts")
            stt = getattr(stt_mod, "_instance", None) if stt_mod else None
            tts = getattr(tts_mod, "_instance", None) if tts_mod else None
            out["stt"] = stt.status() if stt is not None and stt.loaded else "HuBERT: loads on first voice request"
            out["tts"] = tts.status() if tts is not None and tts.loaded else "KemeTone: loads on first voice request"
        return out


# ---------------------------------------------------------------- serializers
def _person(p, counts: dict[int, int] | None = None) -> dict[str, Any]:
    from memory import embeddings_manager as em
    from memory.memory_manager import relationship_ar
    n = counts.get(p.id, 0) if counts is not None else em.count_for_person(p.id)
    return {"id": p.id, "name": p.name, "relationship": p.relationship_ or "",
            "relationship_ar": relationship_ar(p.relationship_ or ""), "description": p.description or "",
            "announcement": p.announcement or "", "face_count": n,
            "photo_url": f"/api/v1/assistant/people/{p.id}/photo" if n else None,
            "created_at": p.created_at.isoformat() if p.created_at else None}


def _memory(m, names: dict[int, str]) -> dict[str, Any]:
    return {"id": m.id, "title": m.title or "", "content": m.content, "verified": bool(m.verified),
            "person_id": m.person_id, "person_name": names.get(m.person_id) if m.person_id else None,
            "created_at": m.created_at.isoformat() if m.created_at else None,
            "updated_at": m.updated_at.isoformat() if m.updated_at else None}


def _split_kind(description: str) -> tuple[str, str]:
    m = re.match(r"^\[([^\]]+)\]\s*(.*)$", description or "", re.S)
    return (m.group(1), m.group(2)) if m else ("", description or "")


def _join_kind(kind: str, description: str) -> str:
    kind, description = (kind or "").strip(), (description or "").strip()
    return f"[{kind}] {description}".strip() if kind else description


def _reminder(r, now: datetime) -> dict[str, Any]:
    from reminders import reminder_manager as rm
    kind, desc = _split_kind(r.description)
    nxt = rm.next_occurrence(r, now)
    latest = rm.latest_occurrence(r, now)
    done_latest = bool(latest and r.last_fired_at and r.last_fired_at >= latest)
    return {"id": r.id, "title": r.title, "kind": kind, "description": desc,
            "scheduled_time": r.scheduled_time.isoformat(), "recurrence": r.recurrence,
            "enabled": bool(r.enabled), "voice_message": r.voice_message or "",
            "next_occurrence": nxt.isoformat() if nxt else None,
            "latest_occurrence": latest.isoformat() if latest else None,
            "latest_occurrence_done": done_latest,
            "last_fired_at": r.last_fired_at.isoformat() if r.last_fired_at else None}


async def _read_upload(upload: UploadFile) -> bytes:
    data = await upload.read(MAX_UPLOAD_BYTES + 1)
    if not data:
        raise HTTPException(400, "Empty upload")
    if len(data) > MAX_UPLOAD_BYTES:
        raise HTTPException(413, "Upload too large")
    return data


def _decode_image(data: bytes):
    import cv2
    import numpy as np
    img = cv2.imdecode(np.frombuffer(data, dtype=np.uint8), cv2.IMREAD_COLOR)
    if img is None:
        raise HTTPException(415, "Not a readable image (JPEG/PNG/WebP/BMP)")
    return img


# ---------------------------------------------------------------- router
def build_assistant_router(settings, db, broadcast, require_admin_token) -> APIRouter:
    router = APIRouter(prefix="/api/v1/assistant", tags=["assistant"],
                       dependencies=[Depends(require_admin_token)])
    loop_holder: dict[str, asyncio.AbstractEventLoop] = {}

    with db.connect() as conn:                     # additive table in the backend DB
        conn.executescript("""
        CREATE TABLE IF NOT EXISTS assistant_activity(id INTEGER PRIMARY KEY, created_at TEXT NOT NULL,
            kind TEXT NOT NULL, title TEXT NOT NULL, details TEXT NOT NULL);
        CREATE INDEX IF NOT EXISTS assistant_activity_latest ON assistant_activity(id DESC);
        """)

    def push(message: dict):
        loop = loop_holder.get("loop")
        if loop and loop.is_running():
            asyncio.run_coroutine_threadsafe(broadcast(message), loop)

    def activity(kind: str, title: str, details: dict | None = None):
        with db.connect() as conn:
            conn.execute("INSERT INTO assistant_activity(created_at,kind,title,details) VALUES(?,?,?,?)",
                         (datetime.now(timezone.utc).isoformat(), kind, title,
                          json.dumps(details or {}, ensure_ascii=False)))
        push({"type": "assistant_activity", "kind": kind, "title": title})

    def notify(category: str, message: str) -> bool:
        created = db.add_alert(category, category, message, settings.alert_dedupe_seconds)
        if created:
            push({"type": "alert", "category": category})
        activity("help", message)
        return True                                # the alert exists (new or within dedupe window)

    core = AssistantCore(notify)

    # ---- reminder scheduler (moved here from the retired Streamlit app) -------------
    scheduler_holder: dict[str, Any] = {}

    def _announce(message: str, rid: int) -> None:
        created = db.add_alert(f"reminder_{rid}", "reminder", message, settings.alert_dedupe_seconds)
        if created:
            push({"type": "alert", "category": "reminder", "reminder_id": rid})
        activity("reminder_fired", message, {"reminder_id": rid})
        try:
            from audio.audio_manager import AudioManager
            from config.hardware_settings import HardwareSettings
            from config.voice_settings import VoiceSettings
            from hardware.pico_audio import PicoAudioClient
            if "speaker" not in scheduler_holder:
                vs = VoiceSettings.from_env()
                scheduler_holder["speaker"] = AudioManager(
                    cooldown_s=0, output=vs.audio_output, pico_player=PicoAudioClient(HardwareSettings.from_env()))
            scheduler_holder["speaker"].speak(message)       # plays on host/pico per AUDIO_OUTPUT
        except Exception:
            log.exception("Reminder speech failed (alert was still created)")

    def start_scheduler() -> bool:
        import os
        if os.getenv("REMINDER_SCHEDULER", "1").strip() in {"0", "false", "no"}:
            return False
        if "scheduler" in scheduler_holder:
            return True
        try:
            core.ensure()
            from reminders.scheduler import ReminderScheduler
            sched = ReminderScheduler(on_fire=_announce)
            sched.start()
            scheduler_holder["scheduler"] = sched
            log.info("Reminder scheduler started in the backend")
            return True
        except Exception:
            log.exception("Reminder scheduler could not start")
            return False

    router.start_scheduler = start_scheduler                  # called by create_app (main.py)
    router.announce = _announce                               # what fires for each due reminder
    router.stop_scheduler = lambda: scheduler_holder.get("scheduler") and scheduler_holder["scheduler"].stop()

    async def remember_loop():                     # app uses lifespan, so no startup hook here
        loop_holder.setdefault("loop", asyncio.get_running_loop())

    # ---- health / summary ------------------------------------------------------
    @router.get("/health")
    def health():
        try:
            core.ensure()
        except HTTPException:
            pass
        return core.status()

    @router.get("/summary")
    def summary():
        core.ensure()
        from memory import memory_manager as mm, people_manager as pm
        from reminders import reminder_manager as rm
        now = datetime.now()
        with db.connect() as conn:
            acts = [dict(r) for r in conn.execute(
                "SELECT id,created_at,kind,title,details FROM assistant_activity ORDER BY id DESC LIMIT 15")]
        for a in acts:
            a["details"] = json.loads(a["details"])
        alerts = db.list_alerts(20)
        return {"people": len(pm.list_people()), "memories": len(mm.list_memories()),
                "verified_memories": len(mm.list_memories(verified_only=True)),
                "reminders": len(rm.list_reminders()),
                "upcoming": [{"when": n.isoformat(), **_reminder(r, now)} for n, r in rm.upcoming(now, limit=5)],
                "open_alerts": sum(1 for a in alerts if not a.get("acknowledged_at")),
                "recent_alerts": alerts[:5], "recent_activity": acts}

    # ---- people ----------------------------------------------------------------
    @router.get("/people")
    def list_people():
        core.ensure()
        from memory import people_manager as pm
        from memory.embeddings_manager import load_gallery
        counts = {k: int(v.shape[0]) for k, v in load_gallery().items()}
        return {"people": [_person(p, counts) for p in pm.list_people()]}

    @router.post("/people", status_code=201)
    def add_person(body: PersonIn):
        core.ensure()
        from memory import people_manager as pm
        try:
            pid = pm.add_person(body.name, body.relationship, body.description, body.announcement)
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc
        activity("person_added", body.name, {"person_id": pid})
        return _person(pm.get_person(pid))

    @router.get("/people/{person_id}")
    def get_person(person_id: int):
        core.ensure()
        from memory import memory_manager as mm, people_manager as pm
        p = pm.get_person(person_id)
        if p is None:
            raise HTTPException(404, "Person not found")
        out = _person(p)
        out["memories"] = [_memory(m, {p.id: p.name}) for m in mm.list_memories(person_id)]
        return out

    @router.put("/people/{person_id}")
    def update_person(person_id: int, body: PersonPatch):
        core.ensure()
        from memory import people_manager as pm
        fields = {k: v for k, v in body.model_dump().items() if v is not None}
        try:
            pm.update_person(person_id, **fields)
        except KeyError as exc:
            raise HTTPException(404, "Person not found") from exc
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc
        return _person(pm.get_person(person_id))

    @router.delete("/people/{person_id}")
    def delete_person(person_id: int):
        core.ensure()
        from memory import people_manager as pm
        p = pm.get_person(person_id)
        if p is None or not pm.delete_person(person_id):
            raise HTTPException(404, "Person not found")
        activity("person_deleted", p.name, {"person_id": person_id})
        return {"deleted": True}

    @router.post("/people/{person_id}/photos")
    async def add_photos(person_id: int, images: list[UploadFile] = File(...),
                         face_index: int | None = Form(default=None),
                         allow_similar: bool = Form(default=False)):
        await remember_loop()
        core.ensure()
        from memory import people_manager as pm
        if pm.get_person(person_id) is None:
            raise HTTPException(404, "Person not found")
        payloads = [(u.filename or f"image{i}", await _read_upload(u)) for i, u in enumerate(images)]

        def work():
            from memory.enrollment import enroll_image
            results = []
            for name, data in payloads:
                try:
                    img = _decode_image(data)
                except HTTPException as exc:
                    results.append({"file": name, "status": "unreadable", "message": exc.detail})
                    continue
                r = enroll_image(core.pipeline, person_id, img, face_index, allow_similar)
                results.append({"file": name, **r.__dict__})
            return results

        results = await asyncio.get_running_loop().run_in_executor(None, work)
        saved = sum(r["status"] == "saved" for r in results)
        if saved:
            activity("photos_enrolled", pm.get_person(person_id).name, {"person_id": person_id, "saved": saved})
        return {"saved": saved, "results": results, "person": _person(pm.get_person(person_id))}

    @router.get("/people/{person_id}/photo")
    def person_photo(person_id: int):
        core.ensure()
        from database.db import session_scope
        from database.models import FaceEmbedding
        with session_scope() as s:
            rows = (s.query(FaceEmbedding.image_path).filter_by(person_id=person_id)
                    .order_by(FaceEmbedding.id).all())
        for (path,) in rows:
            if path and Path(path).is_file():
                return FileResponse(path, media_type="image/jpeg")
        raise HTTPException(404, "No photo stored for this person")

    # ---- memories --------------------------------------------------------------
    @router.get("/memories")
    def list_memories(person_id: int | None = None, verified_only: bool = False, q: str = ""):
        core.ensure()
        from audio.arabic_text import normalize_for_matching
        from memory import memory_manager as mm, people_manager as pm
        names = {p.id: p.name for p in pm.list_people()}
        items = mm.list_memories(person_id, verified_only)
        if q.strip():
            needle = normalize_for_matching(q)
            items = [m for m in items if needle in normalize_for_matching(
                f"{m.title} {m.content} {names.get(m.person_id, '')}")]
        return {"memories": [_memory(m, names) for m in items]}

    @router.post("/memories", status_code=201)
    def add_memory(body: MemoryIn):
        core.ensure()
        from memory import memory_manager as mm, people_manager as pm
        if body.person_id is not None and pm.get_person(body.person_id) is None:
            raise HTTPException(422, "person_id does not exist")
        try:
            mid = mm.add_memory(body.title, body.content, body.person_id, body.verified)
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc
        activity("memory_added", body.title or body.content[:40], {"memory_id": mid})
        names = {p.id: p.name for p in pm.list_people()}
        return next(_memory(m, names) for m in mm.list_memories() if m.id == mid)

    @router.put("/memories/{memory_id}")
    def update_memory(memory_id: int, body: MemoryPatch):
        core.ensure()
        from memory import memory_manager as mm, people_manager as pm
        fields = {k: v for k, v in body.model_dump(exclude={"clear_person"}).items() if v is not None}
        if body.clear_person:
            fields["person_id"] = None
        if "content" in fields and not str(fields["content"]).strip():
            raise HTTPException(422, "Content is required.")
        try:
            mm.update_memory(memory_id, **fields)
        except KeyError as exc:
            raise HTTPException(404, "Memory not found") from exc
        names = {p.id: p.name for p in pm.list_people()}
        return next(_memory(m, names) for m in mm.list_memories() if m.id == memory_id)

    @router.delete("/memories/{memory_id}")
    def delete_memory(memory_id: int):
        core.ensure()
        from memory import memory_manager as mm
        if not mm.delete_memory(memory_id):
            raise HTTPException(404, "Memory not found")
        return {"deleted": True}

    # ---- reminders -------------------------------------------------------------
    @router.get("/reminders")
    def list_reminders():
        core.ensure()
        from reminders import reminder_manager as rm
        now = datetime.now()
        return {"reminders": [_reminder(r, now) for r in rm.list_reminders()],
                "kinds": REMINDER_KINDS, "recurrences": list(rm.RECURRENCES)}

    @router.get("/reminders/today")
    def reminders_today():
        core.ensure()
        from reminders import reminder_manager as rm
        now = datetime.now()
        today, out = now.date(), []
        for r in rm.list_reminders():
            if not r.enabled and r.recurrence != "once":
                continue
            item = _reminder(r, now)
            times = []
            latest = rm.latest_occurrence(r, now)
            if latest and latest.date() == today:
                times.append((latest, item["latest_occurrence_done"]))
            nxt = rm.next_occurrence(r, now)
            if nxt and nxt.date() == today:
                times.append((nxt, False))
            for when, done in times:
                out.append({**item, "when": when.isoformat(), "done": done})
        out.sort(key=lambda x: x["when"])
        return {"date": today.isoformat(), "reminders": out}

    @router.post("/reminders", status_code=201)
    def add_reminder(body: ReminderIn):
        core.ensure()
        from reminders import reminder_manager as rm
        try:
            rid = rm.add_reminder(body.title, body.scheduled_time.replace(tzinfo=None), body.recurrence,
                                  _join_kind(body.kind, body.description), body.voice_message, body.enabled)
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc
        activity("reminder_added", body.title, {"reminder_id": rid})
        return _reminder(rm.get_reminder(rid), datetime.now())

    @router.put("/reminders/{reminder_id}")
    def update_reminder(reminder_id: int, body: ReminderPatch):
        core.ensure()
        from reminders import reminder_manager as rm
        current = rm.get_reminder(reminder_id)
        if current is None:
            raise HTTPException(404, "Reminder not found")
        fields = {k: v for k, v in body.model_dump(exclude={"kind", "description"}).items() if v is not None}
        if "scheduled_time" in fields:
            fields["scheduled_time"] = fields["scheduled_time"].replace(tzinfo=None)
        if body.kind is not None or body.description is not None:
            kind, desc = _split_kind(current.description)
            fields["description"] = _join_kind(body.kind if body.kind is not None else kind,
                                               body.description if body.description is not None else desc)
        try:
            rm.update_reminder(reminder_id, **fields)
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc
        return _reminder(rm.get_reminder(reminder_id), datetime.now())

    @router.delete("/reminders/{reminder_id}")
    def delete_reminder(reminder_id: int):
        core.ensure()
        from reminders import reminder_manager as rm
        if not rm.delete_reminder(reminder_id):
            raise HTTPException(404, "Reminder not found")
        return {"deleted": True}

    # ---- voice -----------------------------------------------------------------
    def _turn_result(turn, output: str) -> dict[str, Any]:
        audio_url, played = None, None
        if turn.wav_path:
            audio_url = f"/api/v1/assistant/audio/{Path(turn.wav_path).name}"
            if output in {"speaker", "bracelet"}:
                from config.hardware_settings import HardwareSettings
                from hardware.pico_audio import PicoAudioClient
                ok, msg = PicoAudioClient(HardwareSettings.from_env()).play_wav(Path(turn.wav_path))
                played = {"speaker": ok, "message": msg}
        activity("voice", turn.transcript or "(no speech)",
                 {"intent": turn.intent.name.value, "reply": turn.reply_text})
        return {"transcript": turn.transcript, "intent": turn.intent.name.value,
                "confidence": turn.intent.confidence, "reply_text": turn.reply_text,
                "audio_url": audio_url, "playback": played, "errors": turn.errors}

    @router.post("/voice/turn")
    async def voice_turn(audio: UploadFile = File(...), output: str = Form(default="phone")):
        if output not in OUTPUTS:
            raise HTTPException(422, "output must be phone, speaker or none")
        await remember_loop()
        core.ensure()
        data = await _read_upload(audio)
        turn = await asyncio.get_running_loop().run_in_executor(None, core.assistant.handle_audio, data)
        return await asyncio.get_running_loop().run_in_executor(None, _turn_result, turn, output)

    @router.post("/voice/text")
    async def voice_text(body: TextTurnIn):
        if body.output not in OUTPUTS:
            raise HTTPException(422, "output must be phone, speaker or none")
        await remember_loop()
        core.ensure()
        turn = await asyncio.get_running_loop().run_in_executor(None, core.assistant.handle_text, body.text)
        return await asyncio.get_running_loop().run_in_executor(None, _turn_result, turn, body.output)

    @router.get("/audio/{name}")
    def audio_file(name: str):
        core.ensure()
        from config.settings import SETTINGS
        if not AUDIO_NAME.match(name):
            raise HTTPException(404, "Not found")
        path = SETTINGS.audio_dir / name
        if not path.is_file():
            raise HTTPException(404, "Not found")
        return FileResponse(path, media_type="audio/wav")

    # ---- face recognition ------------------------------------------------------
    def _recognize(img, speak: bool, source: str) -> dict[str, Any]:
        from memory import people_manager as pm
        from memory.embeddings_manager import load_gallery
        from memory.memory_manager import build_person_message_ar
        results = core.pipeline.analyze(img, gallery=load_gallery())
        people = {p.id: p for p in pm.list_people()}
        faces = []
        for r in results:
            item = {"bbox": list(r.face.bbox), "detector_score": round(r.face.det_score, 3)}
            if r.match is None:
                item.update(status="unclear", quality_issues=list(r.face.quality_issues))
            else:
                item.update(status=r.match.status.value,
                            similarity=None if r.match.similarity is None else round(r.match.similarity, 3))
                if r.match.is_known and r.match.person_id in people:
                    item["person"] = _person(people[r.match.person_id])
            faces.append(item)
        best = next((f for f in faces if f.get("person")), None)
        if best:
            message = build_person_message_ar(best["person"]["id"], max_memories=1)
        elif not faces:
            message = "مش شايف حد في الصورة."
        elif all(f["status"] == "unclear" for f in faces):
            from assistant.responses import FACE_UNCLEAR
            message = FACE_UNCLEAR
        else:
            message = "مش عارف الشخص ده. ممكن تسأله عن اسمه، أو تسأل اللي بيراعيك."
        audio_url = None
        if speak:
            wav = core.assistant.speaker.speak(message)
            if wav:
                audio_url = f"/api/v1/assistant/audio/{Path(wav).name}"
        activity("recognition", best["person"]["name"] if best else ("no face" if not faces else "unknown"),
                 {"source": source, "faces": len(faces)})
        return {"source": source, "faces": faces, "best": best, "message": message, "audio_url": audio_url,
                "image_size": [int(img.shape[1]), int(img.shape[0])]}

    @router.post("/face/recognize")
    async def recognize_upload(image: UploadFile = File(...), speak: bool = Form(default=False)):
        await remember_loop()
        core.ensure()
        img = _decode_image(await _read_upload(image))
        return await asyncio.get_running_loop().run_in_executor(None, _recognize, img, speak, "upload")

    @router.post("/face/recognize-camera")
    async def recognize_camera(speak: bool = Form(default=False)):
        await remember_loop()
        core.ensure()

        def work():
            cam = core.camera(timeout=6)
            try:
                if not cam.settings.is_configured:
                    raise HTTPException(503, "ESP32-CAM is not configured (ESP32_CAM_* in .env)")
                img = cam.read_snapshot()
                if img is None:
                    raise HTTPException(503, f"ESP32-CAM not reachable ({cam.last_error or 'no frame'})")
            finally:
                cam.close()
            return _recognize(img, speak, "esp32_camera")

        return await asyncio.get_running_loop().run_in_executor(None, work)

    # ---- pronunciation (Egyptian tashkeel lexicon; moved from the Streamlit page) -------
    @router.get("/pronunciation")
    def pronunciation_list():
        core.ensure()
        from audio import arabic_text as at
        from memory import people_manager as pm
        entries = at.read_lexicon(at.user_lexicon_path())
        names = [p.name for p in pm.list_people() if at.has_arabic(p.name) and at.untashkeeled_words(p.name)]
        return {"entries": [{"word": k, "vocalized": v} for k, v in sorted(entries.items())],
                "names_missing_tashkeel": names}

    @router.post("/pronunciation", status_code=201)
    def pronunciation_add(body: PronunciationIn):
        core.ensure()
        from audio import arabic_text as at
        try:
            at.save_user_pronunciation(body.word, body.vocalized)
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc
        activity("pronunciation", f"{body.word} → {body.vocalized}")
        return {"word": at.lexicon_key(body.word), "vocalized": body.vocalized.strip()}

    @router.delete("/pronunciation/{word}")
    def pronunciation_delete(word: str):
        core.ensure()
        from audio import arabic_text as at
        if not at.delete_user_pronunciation(word):
            raise HTTPException(404, "No such entry")
        return {"deleted": True}

    @router.post("/pronunciation/preview")
    async def pronunciation_preview(body: PreviewIn):
        core.ensure()
        from audio import arabic_text as at
        out = {"tashkeel": at.prepare_for_tts(body.text), "missing": at.untashkeeled_words(body.text), "audio_url": None}
        if body.speak:
            wav = await asyncio.get_running_loop().run_in_executor(None, core.assistant.speaker.speak, body.text)
            if wav:
                out["audio_url"] = f"/api/v1/assistant/audio/{Path(wav).name}"
        return out

    # ---- help ------------------------------------------------------------------
    @router.post("/help")
    async def help_request(body: HelpIn):
        await remember_loop()
        core.ensure()
        msg = body.message.strip() or "Patient pressed the help button in the mobile app."
        notify("help_request", msg)
        from assistant.responses import caregiver_reply
        return {"alert_created": True, "reply_text": caregiver_reply(True)}

    # ---- hardware --------------------------------------------------------------
    @router.get("/hardware")
    def hardware():
        core.ensure()
        now = datetime.now(timezone.utc)

        def age(ts: str | None) -> float | None:
            try:
                t = datetime.fromisoformat(ts)
                if t.tzinfo is None:
                    t = t.replace(tzinfo=timezone.utc)
                # Pico wall clock can be a few seconds ahead of the laptop.
                # A future timestamp is current data, never a negative age.
                return max(0.0, round((now - t).total_seconds(), 1))
            except (TypeError, ValueError):
                return None

        # Keep the sensor dashboard responsive if the camera has dropped off Wi-Fi.
        cam = core.camera(timeout=1)
        cam_out: dict[str, Any] = {"configured": cam.settings.is_configured,
                                   "problems": cam.settings.validate(),
                                   "stream_url": cam.settings.stream_url}
        if cam.settings.is_configured and cam.settings.status_url:
            st = cam.fetch_status()
            cam_out.update(reachable=st is not None, status=st, error=None if st else cam.last_error)
        elif cam.settings.is_configured:
            ok, msg = cam.test_connection()
            cam_out.update(reachable=ok, status=None, error=None if ok else msg)
        cam.close()
        devices = []
        for d in db.list_devices():
            d = dict(d)
            d["details"] = json.loads(d["details"]) if isinstance(d.get("details"), str) else d.get("details")
            d["connected"] = bool(d["connected"])
            d["age_seconds"] = age(d.get("timestamp"))
            devices.append(d)
        gps = db.latest_gps()
        if gps:
            gps = dict(gps)
            gps["age_seconds"] = age(gps.get("received_at") or gps.get("timestamp"))
        latest = db.latest_reading()
        sensors = None
        if latest:
            sensors = {**latest["reading"], "received_at": latest["received_at"],
                       "age_seconds": age(latest["received_at"])}
        last_valid_gps = db.latest_valid_gps()
        if last_valid_gps:
            last_valid_gps["age_seconds"] = age(last_valid_gps.get("received_at") or last_valid_gps.get("timestamp"))
        return {"backend": {"ok": True, "time": now.isoformat(), "device_auth_configured": bool(settings.device_token)},
                "assistant": core.status(), "camera": cam_out, "pico_devices": devices,
                "gps": gps, "last_valid_gps": last_valid_gps, "sensors": sensors,
                "note": "Pico data is what the Pico W last sent over Wi-Fi; age_seconds shows how old it is."}

    return router
