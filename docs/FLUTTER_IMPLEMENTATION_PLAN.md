# Flutter implementation plan

> **2026-11-29: the Streamlit frontend was retired** after the Flutter app was verified on the phone
> (backup: `D:\dev_cache\backups\Alzheimer_Assistant_with_streamlit_20261129_125119`). The backend now
> also runs the reminder scheduler, and the pronunciation editor moved to the app.


Goal: an Android app (`mobile/`) that is a **second frontend** for the existing system. Streamlit
stays untouched and keeps working; both frontends use the same data and the same AI.

## 1. Target architecture

```
Flutter app (phone, same Wi-Fi as the laptop)
   │  HTTPS-less LAN HTTP, header X-Admin-Token
   ▼
backend/ (FastAPI :8100)  ── existing routes (devices, GPS, alerts, profile, live WS)  [unchanged]
   └─ NEW additive router /api/v1/assistant/*  (backend/app/assistant_api.py)
          │  imports the existing Python modules from app/ (no copied logic)
          ├─ memory.people_manager / memory_manager / embeddings_manager  → app/data/database/assistant.db
          ├─ reminders.reminder_manager
          ├─ ai.recognition_pipeline + ai.face_matcher (InsightFace)
          ├─ assistant.voice_assistant (HuBERT STT → intents → replies → KemeTone TTS)
          ├─ ai.esp32_camera (camera snapshot/status over HTTP)
          └─ hardware.pico_audio (optional playback on the Pico W speaker, Wi-Fi)
Streamlit (app/app.py) ── unchanged, same SQLite file, still owns the Pico USB serial + scheduler
```

Why extend `backend/` instead of a new server: the backend is already the LAN service the
devices talk to, it already has admin-token auth, alerts, devices and the live WebSocket. A
router that **imports** the app's modules adds HTTP access without duplicating any AI or business
logic and without touching existing routes (backward compatible).

Rules kept on purpose:
- The backend does **not** start the reminder scheduler (Streamlit already fires reminders; two
  schedulers would announce twice) and does **not** open the Pico USB serial port (Streamlit owns
  COM3). Pico status comes from the Wi-Fi telemetry the backend already stores.
- Models (HuBERT, KemeTone, InsightFace) load lazily on first use in the backend process.
- Heavy routes are synchronous FastAPI handlers → run in the threadpool, never block the loop.

## 2. Flutter app architecture

State management: **Riverpod** (`flutter_riverpod`).
- `AsyncValue` gives loading / data / error states for every screen for free (required states).
- Providers are overridable in tests (fake API client without code generation or mocks of
  framework classes), which keeps widget/navigation tests simple.
- Less boilerplate than Bloc for a CRUD-heavy app with a few streams; no build_runner needed.

```
mobile/lib/
  main.dart, app.dart                 MaterialApp.router, theme, RTL/locale
  core/
    config/        app_config.dart     base URL + token (secure storage), env defaults
    networking/    api_client.dart     dio: base URL, X-Admin-Token, timeouts, errors, uploads
                   api_exception.dart
    theme/         app_theme.dart, colors.dart, typography (Cairo, bundled)
    localization/  l10n (ARB: ar default, en)
    widgets/       glass_card, clay_button, mic_orb, state_views (loading/empty/error), stat_tile …
  features/
    onboarding/    splash, connect-to-laptop screen (URL + token), mode chooser
    patient/       patient home (big mic orb + 4 large tiles + help)
    voice_assistant/  record → upload → transcript → reply → play
    face_recognition/ recognize from the ESP32-CAM or phone photo → warm result card
    reminders/     patient "today" list + caregiver management
    memories/      patient important memories + caregiver CRUD/search
    people/        list / add / edit / delete / upload photos (enrollment)
    caregiver/     dashboard (stats, activity, upcoming, devices, quick actions)
    hardware_status/ camera, Pico, GPS, backend health (real data only)
  services/        audio_recorder, audio_player wrappers
```

Packages: `flutter_riverpod`, `dio`, `go_router`, `flutter_secure_storage`, `shared_preferences`,
`record` (mic), `just_audio` (playback with auth header), `image_picker` (photos/camera),
`intl` + `flutter_localizations`. Arabic font **Cairo** bundled (no runtime font download).
3D look: gradients, soft shadows, glass blur and "clay" icon tiles drawn by Flutter (cheap on
low-end phones); no 3D engine.

## 3. Minimal backend change (additive, backward compatible)

New file `backend/app/assistant_api.py`, mounted with one `include_router` line. All routes need
`X-Admin-Token` (same dependency as existing admin routes). Proposed routes:

| Method | Path | Reuses |
|---|---|---|
| GET | `/api/v1/assistant/health` | module availability, model load state |
| GET | `/api/v1/assistant/summary` | counts, upcoming reminders, recent activity |
| GET/POST | `/api/v1/assistant/people` | `people_manager.list_people/add_person` (+ face counts) |
| GET/PUT/DELETE | `/api/v1/assistant/people/{id}` | `get_person/update_person/delete_person` |
| POST | `/api/v1/assistant/people/{id}/photos` | multipart images → same enrollment rules as Streamlit |
| GET | `/api/v1/assistant/people/{id}/photo` | first stored face crop (JPEG) |
| GET/POST | `/api/v1/assistant/memories` | `memory_manager` (`?person_id`, `?verified_only`, `?q`) |
| PUT/DELETE | `/api/v1/assistant/memories/{id}` | `update_memory/delete_memory` |
| GET/POST | `/api/v1/assistant/reminders` | `reminder_manager` (+ next occurrence, kind) |
| PUT/DELETE | `/api/v1/assistant/reminders/{id}` | `update_reminder/delete_reminder` |
| GET | `/api/v1/assistant/reminders/today` | `upcoming()` filtered to today |
| POST | `/api/v1/assistant/voice/turn` | multipart audio → `VoiceAssistant.handle_audio` |
| POST | `/api/v1/assistant/voice/text` | text → `VoiceAssistant.handle_text` |
| GET | `/api/v1/assistant/audio/{file}` | generated KemeTone WAV |
| POST | `/api/v1/assistant/face/recognize` | multipart image → `RecognitionPipeline.analyze` + gallery |
| POST | `/api/v1/assistant/face/recognize-camera` | ESP32-CAM snapshot → same pipeline |
| POST | `/api/v1/assistant/help` | adds a `help_request` alert (existing alerts table) + live push |
| GET | `/api/v1/assistant/hardware` | ESP32-CAM `/status`, Pico + GPS from existing devices/gps tables, backend health |

## 4. Phases and status labels

Phases follow the brief (inspection → setup/theme/RTL/navigation → patient & caregiver screens →
voice/face/hardware integration → refinement/tests). Every feature is reported with one of:
**UI IMPLEMENTED · API INTEGRATED · SOFTWARE TESTED · DEVICE TESTED · PENDING**
(see `FEATURE_PARITY_CHECKLIST.md`). A screen existing is never reported as "integrated".

## 5. Tooling on this PC

No Flutter or Android SDK was installed. Installed on D: (C: is full): Flutter 3.50.1 stable
(`D:\dev_tools\flutter`), Android SDK (`D:\dev_tools\android-sdk`: platform-tools, android-36,
build-tools 36), Gradle/pub caches on D:. Test device: the user's Android phone over USB
(no emulator, by choice), on the same Wi-Fi as the laptop.
