# Existing API documentation (inspected 2026-11-29)

> **2026-11-29: the Streamlit frontend was retired** after the Flutter app was verified on the phone
> (backup: `D:\dev_cache\backups\Alzheimer_Assistant_with_streamlit_20261129_125119`). The backend now
> also runs the reminder scheduler, and the pronunciation editor moved to the app.


This documents what **actually exists** in `D:\Alzheimer_Assistant` before any Flutter work.
Nothing here is invented: every route below is read from `backend/app/main.py`,
`backend/app/schemas.py` and `firmware/esp32_cam/esp32_cam.ino`.

## 1. How the Streamlit app works today (important)

`app/app.py` (Streamlit) does **not** call any HTTP API. Every page imports the Python modules
directly and runs them **inside the Streamlit process**:

| Streamlit page | Python modules it calls directly |
|---|---|
| Dashboard | `memory.people_manager`, `memory.memory_manager`, `reminders.reminder_manager`, `ai.esp32_camera`, `audio.stt_engine`, `ui.services` |
| People | `memory.people_manager` (`add_person`, `update_person`, `delete_person`, `list_people`), `memory.embeddings_manager.count_for_person` |
| Face Enrollment | `ai.recognition_pipeline.RecognitionPipeline` (detector + recognizer), `ai.face_matcher.match`, `memory.embeddings_manager.add_embedding` — rules: exactly one chosen face, quality gate, skip near-duplicates (≥ 0.97), warn when similar to someone else |
| Image Recognition Testing | `RecognitionPipeline.analyze(img, gallery)`, `memory.memory_manager.build_person_message` |
| Memories | `memory.memory_manager` (`add/list/update/delete_memory`, `verified` flag) |
| Reminders | `reminders.reminder_manager` (`add/list/update/delete_reminder`, `upcoming`, recurrence once/daily/weekly; the reminder *type* is stored as a `[Kind]` prefix in `description`) + `reminders.scheduler.ReminderScheduler` (fires inside Streamlit) |
| Voice Assistant | `assistant.voice_assistant.VoiceAssistant.handle_audio/handle_text` → `AssistantTurn(transcript, intent, reply_text, wav_path, errors)`; HuBERT STT (`audio.stt_engine`), KemeTone TTS (`audio.kemetone_tts`), tashkeel lexicon (`audio.arabic_text`) |
| Camera Settings / Devices | `ai.esp32_camera.ESP32Camera` (HTTP to the camera), `ai.camera_stream.CameraStream`, `hardware.pico_link.PicoLink` (**USB serial COM3 — owned by the Streamlit process**), `hardware.pico_audio.PicoAudioClient` (Wi-Fi TCP to the Pico speaker) |

Data store: SQLite `app/data/database/assistant.db` (SQLAlchemy models in `app/database/models.py`:
`Person`, `FaceEmbedding`, `Memory`, `Reminder`, `Setting`). Face crops: `app/data/faces/<person_id>/`.
Generated speech: `app/data/audio/*.wav`. Caregiver pronunciation entries: `app/data/pronunciation.tsv`.

## 2. Backend HTTP API (FastAPI, `backend/`, port 8100)

Base URL: `http://<laptop-LAN-IP>:8100`. Separate SQLite: `data/bracelet.sqlite3`.
Auth: header **`X-Device-Token`** (boards) or **`X-Admin-Token`** (caregiver/admin); both come
from the root `.env` (`BRACELET_DEVICE_TOKEN`, `BRACELET_ADMIN_TOKEN`). Missing token config → 503.

| Method | Path | Auth | Body / params | Returns |
|---|---|---|---|---|
| GET | `/health` | — | — | `{status, service, device_auth_configured}` |
| POST | `/api/v1/sensors/measurements` | device | `SensorReading` (device_id, sequence, timestamp, heart_rate_bpm, spo2_percent, acceleration_m_s2, gyroscope_deg_s, valid, sensor_status, pulse_sensor, uptime_ms) | `{accepted, sequence}` |
| GET | `/api/v1/sensors/latest` | admin | — | latest reading or `{reading: null}` |
| POST | `/api/v1/gps` | device | `GPSUpdate` (device_id, timestamp, latitude, longitude, fix_valid, satellites, hdop) | geofence result (`geofence_event`, `new_alert`, …) |
| POST | `/api/v1/events/movement` | device | `MovementEvent` (event_type ∈ possible_fall, unusual_movement, button_press, device_warning) | `{accepted, duplicate}` |
| POST | `/api/v1/devices/status` | device | `DeviceStatus` (device_id, component, connected, details) | `{updated}` |
| GET | `/api/v1/devices` | admin | — | `{devices: [...]}` (latest status per device/component, sent by the Pico over Wi-Fi) |
| PUT/GET | `/api/v1/config/safe-zone` | admin | `SafeZone` (latitude, longitude, radius_meters, hysteresis_meters) | zone / `{configured:false}` |
| PUT/GET | `/api/v1/profile` | admin | `PatientProfile` (display_name, familiar_places, caregiver_name, caregiver_phone, guidance_notes) | profile |
| GET | `/api/v1/alerts?limit=` | admin | 1–500 | `{alerts: [...]}` |
| POST | `/api/v1/alerts/{id}/acknowledge` | admin | `{acknowledged_by}` | `{acknowledged}` / 404 |
| POST | `/api/v1/guidance/turn` | admin | `conversation_id` | **503** — it called the removed Deepgram/Gemini service (port 8102) |
| POST | `/api/v1/camera/frame` | device | multipart `image` | **503** — it called the removed YuNet/SFace service (port 8101) |
| WS | `/api/v1/live` | admin (header) | — | pushes `sensor_reading`, `gps_update`, `alert`, `face_recognition` messages |

## 3. ESP32-CAM HTTP (firmware/esp32_cam)

`GET http://<cam-ip>/capture` (JPEG) · `GET http://<cam-ip>:81/stream` (MJPEG) ·
`GET http://<cam-ip>/status` (JSON: camera_ok, sensor, sensor_pid, framesize, psram, rssi, ip,
uptime_s, free_heap). No auth; LAN only.

## 4. Pico W

USB serial JSON lines to the Streamlit app (`{"type":"gps"|"status",...}`), Wi-Fi telemetry to the
backend routes above (device token), and a TCP speaker server on port 5005 (`KTA1` PCM protocol,
`app/hardware/protocol.py`).

## 5. What is missing for a mobile app

There is **no HTTP API** for: people (list/add/edit/delete, photos), face enrollment, face
recognition (upload or live camera), memories, reminders, the voice assistant (audio in → transcript
+ reply + KemeTone audio out), help requests, or a combined hardware status. These exist only as
in-process Python calls inside Streamlit. The minimal backward-compatible change is described in
`FLUTTER_IMPLEMENTATION_PLAN.md` §3 and implemented as **additive** routes under
`/api/v1/assistant/…` (see §6 below once implemented).

## 6. Added for Flutter (additive, implemented 2026-11-29)

File `backend/app/assistant_api.py`, mounted in `backend/app/main.py` with one `include_router`
line. Every route requires `X-Admin-Token`. Existing routes and Streamlit are unchanged (original
backend tests still pass). Tested by `backend/tests/test_assistant_api.py` (real modules, temporary
DB, real InsightFace photo test) and `mobile/test/api_integration_test.dart` (real running backend).

| Method | Path | Body / params | Returns |
|---|---|---|---|
| GET | `/api/v1/assistant/health` | — | `{core, face_models_loaded, stt, tts}` (cheap; never loads models) |
| GET | `/api/v1/assistant/summary` | — | counts, `upcoming`, `open_alerts`, `recent_alerts`, `recent_activity` |
| GET / POST | `/api/v1/assistant/people` | POST `{name, relationship, description, announcement}` | people list / person (`relationship_ar`, `face_count`, `photo_url`) |
| GET / PUT / DELETE | `/api/v1/assistant/people/{id}` | PUT partial fields | person (+ memories on GET) |
| POST | `/api/v1/assistant/people/{id}/photos` | multipart `images[]`, `face_index?`, `allow_similar?` | per-file `status`: saved, no_face, multiple_faces, poor_quality, duplicate, similar_to_other, unreadable |
| GET | `/api/v1/assistant/people/{id}/photo` | — | JPEG face crop |
| GET / POST | `/api/v1/assistant/memories` | `?q=&person_id=&verified_only=`; POST `{title, content, person_id, verified}` | memories |
| PUT / DELETE | `/api/v1/assistant/memories/{id}` | PUT partial + `clear_person` | memory |
| GET / POST | `/api/v1/assistant/reminders` | POST `{title, scheduled_time, recurrence, kind, description, voice_message, enabled}` | reminders + `kinds`, `recurrences` |
| GET | `/api/v1/assistant/reminders/today` | — | today's occurrences with `when`, `done` |
| PUT / DELETE | `/api/v1/assistant/reminders/{id}` | PUT partial | reminder |
| POST | `/api/v1/assistant/voice/turn` | multipart `audio` (WAV/FLAC/OGG/MP3), `output` = phone/speaker/none (`bracelet` still accepted) | `{transcript, intent, confidence, reply_text, audio_url, playback, errors}` |
| POST | `/api/v1/assistant/voice/text` | `{text, output}` | same as above |
| GET | `/api/v1/assistant/audio/{name}.wav` | — | KemeTone WAV |
| POST | `/api/v1/assistant/face/recognize` | multipart `image`, `speak` | `{faces[{status, similarity, person}], best, message, audio_url}` |
| POST | `/api/v1/assistant/face/recognize-camera` | `speak` | same, from an ESP32-CAM snapshot (503 if unreachable) |
| POST | `/api/v1/assistant/help` | `{message}` | `{alert_created, reply_text}`; adds a `help_request` alert to the existing alerts table |
| GET | `/api/v1/assistant/hardware` | — | backend, models, camera `/status`, Pico devices, GPS, sensors — each with `age_seconds` |

Run: `powershell -File scripts\run_backend.ps1` (port 8100, all interfaces; allow it in Windows
Firewall for the private network only). The backend reads/writes `app/data` (people, faces, audio).

Added after Streamlit was retired: `GET/POST /api/v1/assistant/pronunciation`,
`DELETE /api/v1/assistant/pronunciation/{word}`, `POST /api/v1/assistant/pronunciation/preview`;
the backend runs the reminder scheduler (due reminders → KemeTone on `AUDIO_OUTPUT` + a `reminder`
alert; `REMINDER_SCHEDULER=0` disables).
