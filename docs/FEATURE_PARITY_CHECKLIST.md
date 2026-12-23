# Feature parity checklist — Streamlit vs Flutter

> **2026-11-29: the Streamlit frontend was retired** after the Flutter app was verified on the phone
> (backup: `D:\dev_cache\backups\Alzheimer_Assistant_with_streamlit_20261129_125119`). The backend now
> also runs the reminder scheduler, and the pronunciation editor moved to the app.


Status labels: **UI IMPLEMENTED · API INTEGRATED · SOFTWARE TESTED · DEVICE TESTED · PENDING**.
"Backend API" = the additive `/api/v1/assistant/*` route that exposes the existing Python module.
Updated 2026-11-29. A label is only given when it was actually done:
- *SOFTWARE TESTED* = covered by automated tests (`mobile/test/widget_test.dart` with a test-only API
  double, and/or `mobile/test/api_integration_test.dart` against the **real** backend) and/or checked
  in the Flutter web preview against the real backend.
- *DEVICE TESTED* = run on the team's Android 16 test phone, debug APK, connected to the
  laptop backend — first through `adb reverse tcp:8100` (USB), then **over Wi-Fi** (phone
  192.168.1.5 → laptop 192.168.1.3:8100 on the home network, verified in the backend log).

| # | Feature | Streamlit | Backend API | Flutter screen | Flutter status |
|---|---|---|---|---|---|
| 1 | Dashboard counts | Dashboard | `GET /assistant/summary` | Caregiver Dashboard | **DEVICE TESTED** (real counts: 1 person, 1 alert) |
| 2 | Module status (face, TTS, STT) | Dashboard | `GET /assistant/health` | Hardware Status | API INTEGRATED, SOFTWARE TESTED |
| 3 | Upcoming reminders | Dashboard | `summary.upcoming` | Dashboard | SOFTWARE TESTED (widget) |
| 4 | Recent alerts / activity | Sidebar (in-process) | existing `GET /alerts` + `summary.recent_activity` | Dashboard, Alerts | **DEVICE TESTED** (recent activity shows the phone's recognition and voice turns) |
| 5 | People list / add / edit / delete | People | `/assistant/people` CRUD | People, Add/Edit Person | SOFTWARE TESTED; list **DEVICE TESTED** (1 enrolled family member · 8 photos) |
| 6 | Face enrollment from photos (same rules) | Face Enrollment | `POST /assistant/people/{id}/photos` | Add/Edit Person → photos | API INTEGRATED; backend tested with a real photo (InsightFace); Flutter upload **PENDING device test** |
| 7 | Person photo | — | `GET /assistant/people/{id}/photo` | Avatars, result card | **DEVICE TESTED** (enrolled face crop loads with the auth header) |
| 8 | Recognize a phone photo | Image Recognition Testing | `POST /assistant/face/recognize` | Who is this? → phone camera / gallery | **DEVICE TESTED**: phone-camera photo → recognised the enrolled family member |
| 9 | Recognize from the external ESP32-CAM | Devices → Capture & recognize | `POST /assistant/face/recognize-camera` | Who is this? → external camera | API INTEGRATED; UI unknown-result tested; PENDING (camera + phone on hotspot) |
| 10 | Unknown / unclear face handling | yes | same | Recognition result | SOFTWARE TESTED (widget: unknown shown, never guessed; backend: others = unknown) |
| 11 | Memories CRUD + verified flag | Memories | `/assistant/memories` | Memories (caregiver) | SOFTWARE TESTED (widget + integration) |
| 12 | Search memories (Arabic-normalised) | — (new) | `?q=` | Memories search | SOFTWARE TESTED (backend + integration) |
| 13 | Patient important memories (verified only) | via voice | `?verified_only=true` | Patient memories | SOFTWARE TESTED (widget) |
| 14 | Reminders CRUD, date/time, repeat, kind, enabled | Reminders | `/assistant/reminders` | Reminder Management | SOFTWARE TESTED (widget + integration) |
| 15 | Patient today's reminders | — | `GET /assistant/reminders/today` | Patient today | SOFTWARE TESTED (widget + backend) |
| 16 | Voice turn: record → HuBERT → reply → KemeTone | Voice Assistant | `POST /assistant/voice/turn` | Patient mic orb | **DEVICE TESTED**: the user's real voice on the phone → HuBERT heard «مين اللي قدامي ده» correctly → identify_person → honest reply (camera unreachable) |
| 17 | Typed question | Voice Assistant | `POST /assistant/voice/text` | More → Type a question | SOFTWARE TESTED (integration: intent + reply + audio URL) |
| 18 | Play reply audio | browser player | `GET /assistant/audio/{file}` | Mic orb speaking state, replay | API INTEGRATED; phone fetched the KemeTone WAV (HTTP 200, incl. replays) — audibility to be confirmed by the user |
| 19 | Play reply on the Pico W speaker | Devices | `output=speaker` → existing Pico TCP client | Settings → Play voice on | API INTEGRATED; PENDING device test |
| 20 | Help / contact caregiver | voice intent → in-app alert | `POST /assistant/help` → existing alerts | Patient Help tile | SOFTWARE TESTED (widget + live preview created a real alert) |
| 21 | ESP32-CAM status | Camera Settings / Devices | `GET /assistant/hardware` (live `/status`) | Hardware Status, dashboard card | SOFTWARE TESTED (live preview: honestly shows "not connected" when unreachable) |
| 22 | Pico / sensors / GPS status | Devices (USB serial) | `/assistant/hardware` (backend devices/GPS tables, with age) | Hardware Status, dashboard card | API INTEGRATED; PENDING real Pico telemetry to this backend |
| 23 | Backend connection | — | `/health` | Onboarding, status card | **DEVICE TESTED** (connect + token check on the phone) |
| 24 | Pronunciation (tashkeel) editor | Voice Assistant | `/assistant/pronunciation` (+ preview) | More → Pronunciation | SOFTWARE TESTED (backend + widget) |
| 25 | Arabic RTL, large type, 4 screen sizes, no overflow | partial | — | all | SOFTWARE TESTED (4 sizes) + **DEVICE TESTED** on 1080×2340 (Arabic RTL, Cairo font) |
| 26 | English localization (LTR) | — | — | all | SOFTWARE TESTED (widget) |
| 27 | Offline / wrong token / timeout states | — | — | all | SOFTWARE TESTED (widget); no silent auto-retry |
| 28 | Onboarding / connect (URL + token check) | — | `/health` + admin route | Welcome / Connect / Mode | **DEVICE TESTED** (wrong-token message shown correctly, then connected) |
