# Project Context — Alzheimer’s Smart Safety Bracelet

Initial audit date: 2026-12-02; operational bring-up update: 2026-12-02; integrated Pico Shell monitoring update: 2026-12-03. This file describes the files present in this workspace. Claims from other documentation are labelled as documented history until reproduced.

## 1. Project Overview

**CONFIRMED:** The workspace contains an Android/Flutter caregiver and patient app (`mobile/`), a Python FastAPI service (`backend/`), Python voice/face and device-link modules (`app/`), and firmware for Raspberry Pi Pico W and ESP32-CAM (`firmware/`). The intended use is an assistive prototype. The README explicitly says it is not a medical device.

**PARTIAL:** `app/database/` now contains `__init__.py`, `db.py`, and `models.py` from the user-provided package. The package matches the current call-site fields and runtime API, and Assistant Core initializes. Its source states it was newly authored from the documented contract, not recovered from the engineer; migration compatibility with any prior assistant database remains unverified.

## 2. Current Project Status

| Subsystem | Status | Evidence |
|---|---|---|
| Pico W telemetry and sensor status | PASS (live communication) | Current firmware was deployed to COM8 without erasing. Authenticated sensor/GPS/status requests returned HTTP 200; MPU6050, MAX30100 and Wi-Fi reported connected. |
| Pico W live Shell monitor and sensor recovery | SOURCE UPDATED; NOT DEPLOYED AFTER LATEST FIX | User physically ran the previous revision and reported intermittent real MPU/PPG reads and I2C errors. Current source retains last good samples with age/freshness, increases bounded MAX30100 FIFO drain to eight samples, and tracks FIFO overflows. New source has not yet been deployed. Pico firmware suite: 52 passed (host tests only). |
| Pico speaker link | PARTIAL | Pico TCP port 5005 accepted a generated 5.1-second KemeTone clip. Playback acceptance was confirmed; a person still needs to confirm audible quality. |
| Backend device API | PASS (operational) | `scripts/run_backend.ps1` is running on `0.0.0.0:8100`; `/health` returned `ok`, and authenticated latest-reading/device-status routes returned live data. |
| Assistant/data API and reminder scheduler | OPERATIONAL | After the coordinated restart on 2026-12-02, assistant health returned `core=true`; voice/text generated a reply and WAV; hardware, sensors/latest and alerts returned HTTP 200. Scheduler startup previously completed with `REMINDER_SCHEDULER=1`. |
| Python 3.11 environment | PASS (installed) | Project-local `.venv`; CPU PyTorch and app/backend dependencies installed. No system-wide packages installed. |
| AI model preparation | PARTIAL (models loaded; scoped voice check) | InsightFace `buffalo_l`, HuBERT and pinned KemeTone weights are present. A `/voice/text` request generated a reply and KemeTone WAV; actual audio STT and phone playback were not run. |
| ESP32-CAM | PARTIAL (live endpoints; stream is slow) | `192.168.0.70/status` returned HTTP 200, `camera_ok=true`, sensor OV3660; `:81/stream` returned multipart MJPEG HTTP 200 and JPEG frames. Measured sample: 3 frames/19.34 s (~0.16 fps); a later `/capture` read timed out. |
| Mobile application | SOURCE UPDATED; NOT BUILT | Added monitoring, GPS map, and continuous MJPEG source screens plus recognition sampling. Flutter/Dart/Android build tools are unavailable, so build/install/phone UI is unverified. |
| Phone network access | BACKEND READY (phone UI not rechecked) | User previously reported app access; persistent Public/LocalSubnet firewall rule and listener on `0.0.0.0:8100` were verified separately. Assistant Core has since recovered. |
| Other live hardware | PARTIAL | Sensor telemetry is present; current GPS fix is invalid and no last-valid coordinate is stored. ESP32 is online but slow/intermittent as above. |
| Local configuration | PASS (prepared, redacted) | `.env`, Pico `device_secrets.py`, and ESP32 `secrets.h` exist and are git-ignored. Locally generated device/admin tokens are set; Pico token matches backend. Existing Pico Wi-Fi settings were preserved. Values are never recorded here. |

## 3. Confirmed System Architecture

The source describes a local laptop backend and AI/data modules, a phone app communicating with the backend over HTTP, an ESP32-CAM serving camera frames, and a Pico W sending telemetry to the backend and receiving speaker audio over TCP. The new camera screen connects directly to the ESP32 MJPEG URL on the LAN; other app APIs go through the laptop backend.

```mermaid
flowchart LR
  Phone[Flutter Android app] -->|HTTP JSON and uploads; admin token| API[FastAPI backend :8100]
  API -->|assistant routes; imports app modules on demand| Core[Python assistant and data modules]
  Core -->|HTTP snapshot/status| Cam[ESP32-CAM :80 and :81]
  Pico[Pico W sensors, GPS and fall logic] -->|HTTP telemetry; device token| API
  API -->|SQLite telemetry, alerts, profile, settings| DB[(bracelet.sqlite3)]
  Core -->|SQLAlchemy ORM| AppDB[(assistant.db: people, face_embeddings, memories, reminders)]
  Laptop[Host microphone/speakers or Pico audio client] --> Core
  Core -->|TCP PCM16 mono; default port 5005| Pico
  API -.->|legacy proxy URLs :8101 and :8102| Legacy[Old face/voice services absent]
```

**CONFIRMED from code and live bring-up:** backend device APIs use Wi-Fi HTTP and `X-Device-Token`; phone API uses `X-Admin-Token`; backend live events use an authenticated WebSocket. Pico audio uses separate TCP. Current Pico telemetry was accepted over Wi-Fi. The host-side Pico USB JSON client exists in `app/hardware/pico_link.py`, but the current backend assistant hardware status reads backend telemetry.

**PARTIAL:** Assistant database imports and health now work with the supplied contract-derived package. The user reports that the mobile app connects; current people and reminder API GETs succeeded, but no Flutter UI workflow was independently exercised. Legacy camera/guidance proxy routes still forward to absent ports 8101/8102. Voice/face workflows remain unverified.

## 4. Complete Project Folder Structure

Generated and dependency folders are omitted. `dist/` is included because it contains a deliverable APK.

```text
.
├── README.md                         project overview and setup/status claims
├── .env.example                      root configuration template (blank credentials)
├── .gitignore                        secret, data, environment and build exclusions
├── PROJECT_CONTEXT.md                this maintained audit/reference
├── AGENTS.md                         persistent workspace instructions
├── app/                              laptop Python assistant modules
│   ├── ai/                           InsightFace pipeline, camera and matching
│   ├── assistant/                    intent routing, safe replies, voice flow
│   ├── audio/                         STT, TTS, text/audio processing, lexicon
│   ├── config/                        environment-backed host settings
│   ├── hardware/                      camera/Pico host clients and protocol
│   ├── memory/                        people, embeddings and memory operations
│   ├── database/                      SQLAlchemy assistant models/session helpers (contract-derived package)
│   ├── reminders/                     reminder operations and scheduler (DB imports missing)
│   ├── scripts/                        voice, model setup, camera and enrollment scripts
│   ├── tests/                          Python tests, including model/hardware-marked tests
│   └── requirements.txt               Python dependencies
├── backend/
│   ├── app/                            FastAPI routes, settings, SQLite, geofence, forwarding
│   ├── tests/                          FastAPI/device/assistant tests
│   └── requirements.txt               backend dependencies
├── docs/                               project and hardware documentation
│   ├── team_backend/                   inherited hardware-team specs and reports
│   └── ARCHITECTURE.md, HARDWARE.md, VOICE.md, feature/API plans and parity checklist
├── firmware/
│   ├── esp32_cam/                      Arduino camera firmware, pin map, secret template
│   └── pico_w/                         MicroPython sensor/telemetry/speaker firmware and unit tests
├── mobile/                             Flutter app (Android and web assets)
│   ├── lib/core/                       config, API client, models, providers, theme/widgets
│   ├── lib/features/                   patient, caregiver, people, memories, reminders, devices, face, onboarding
│   ├── lib/services/                   recording and audio playback
│   ├── android/                         Android Gradle project, manifests and resources
│   ├── assets/fonts/                    Cairo fonts
│   ├── test/                            widget and real-backend integration tests + synthetic WAV fixture
│   ├── web/                             Flutter web shell/icons
│   ├── pubspec.yaml, pubspec.lock       Dart dependencies and lockfile
│   └── README.md                        app setup and test instructions
├── scripts/                             Windows setup, run, test and phone-connection scripts
└── dist/memory_assistant.apk             prebuilt Android package (not rebuilt/verified here)
```

**CONFIRMED:** The README mentions an external backup at `D:\dev_cache\backups\Alzheimer_Assistant_with_streamlit_20261129_125119`, but that path is absent and D: is not mounted in this environment. A separate older backend exists on the desktop, but it has a different database layout and hardware guidance and was not copied. No Streamlit source is in the current tree. The missing critical location is `app/database/` and its expected modules.

## 5. Hardware Components and Their Roles

**CONFIRMED in firmware/config/docs:** Raspberry Pi Pico W; MPU6050 accelerometer/gyroscope; MAX30100 optical pulse/SpO2 sensor; NEO-6M GPS; MAX98357A I2S amp and speaker; ESP32-CAM with AI-Thinker pin map and HTTP snapshot/stream/status handlers. Pin settings are defined in `firmware/pico_w/config.py`; camera map in `firmware/esp32_cam/camera_pins.h`.

`docs/HARDWARE.md` reports earlier tests dated 2026-11-28. During the 2026-12-02 bring-up, live Pico telemetry/status was received by the backend; MPU6050 and MAX30100 report connected. Current GPS fix is invalid. Speaker service accepted a 5.1-second clip; human listening remains pending. ESP32-CAM at `192.168.0.70` returned status and MJPEG frames; throughput is slow/intermittent. Previously documented negative face-recognition evaluation and intermittent I2C errors remain. Vitals are prototype, non-diagnostic measurements.

## 6. Firmware Architecture

**Pico W — INTEGRATED SOURCE AND USER-REPORTED PHYSICAL EVIDENCE:** MicroPython entry `firmware/pico_w/main.py`; MAX30100/MPU6050 drivers, GPS, movement logic, async Wi-Fi telemetry, speaker TCP server and USB JSON status are integrated. On 2026-12-03 the user physically ran an integrated revision: I2C scan saw 0x68/0x57, both sensors intermittently returned real values but also I2C errors, GPS had no fix, Wi-Fi connected, speaker reported ready, and microphone remained unconfigured. Latest source prints sensor-specific age/freshness, retains last valid samples, drains up to eight MAX30100 samples per bounded acquisition pass, counts FIFO overflow, and reports precise GPS input state. Register setup and wiring were not changed. I2C remains GP4/GP5 at 100 kHz; GPS UART1 GP8/GP9 at 9600 baud; speaker I2S GP18/GP19/GP21. Latest source has not yet been redeployed or physically verified. Host firmware suite: 52 passed; tests are not physical evidence.

**Audio/camera boundaries:** MAX98357A output remains the existing TCP-fed I2S speaker service and does not play continuous tones. INMP441 capture and a voice pipeline are not implemented in this Pico firmware: `MIC_SD_PIN` is reserved, `AudioInterface` is unconfigured, and speaker TX uses the shared BCLK/WS pins. The Shell labels mic/voice as `not_configured` instead of reporting a false connection. ESP32-CAM remains a separate device using its existing communication architecture; the Pico does not control or verify it.

**ESP32-CAM — LIVE ENDPOINTS CONFIRMED:** `/status` at `192.168.0.70` returned HTTP 200, OV3660, `camera_ok=true`, framesize code 10 (firmware selects VGA 640×480 when PSRAM is found). `:81/stream` returned multipart MJPEG and three JPEG frames. The measured sample rate was only ~0.16 fps over 19.34 seconds, and a later `/capture` request timed out. Firmware source has no explicit FPS cap or mobile reconnection logic; the mobile source now reconnects after 3 seconds. Real stream stability/performance remains insufficiently verified.

## 7. Backend Architecture

Python FastAPI entry is `backend/app/main.py`, configured by `backend/app/config.py`. It exposes device telemetry, GPS/geofence, alerts, profile/settings, camera/guidance proxy routes, WebSocket, and an included assistant router. Default port 8100 is specified by `scripts/run_backend.ps1` and the docs. Device services in `services.py` store telemetry and call legacy services on 8101/8102. `assistant_api.py` defines phone CRUD, voice, face, pronunciation, help and hardware routes and starts the reminder scheduler by default (disable with `REMINDER_SCHEDULER=0`).

**OPERATIONAL (live startup, 2026-12-02):** After one graceful stop and runner start, backend `/health` returned `ok`, listener is `0.0.0.0:8100`, and authenticated assistant health returned `core=true`. Hardware, sensors/latest and alerts returned HTTP 200 with live sensor readings. GPS had no valid fix and `last_valid_gps` was absent. Voice text → assistant reply → KemeTone TTS returned HTTP 200; authenticated audio fetch returned `audio/wav`, 282,044 bytes, with RIFF header. Microphone/STT and phone playback were not exercised. No test suites were run.

## 8. AI Services Architecture

No separate AI service process is present; these modules load inside the backend on demand. The 2026-12-02 setup downloaded InsightFace `buffalo_l`, the configured Egyptian HuBERT snapshot and pinned KemeTone weights. HuBERT initialized on CPU; KemeTone synthesized Arabic audio on CPU, which the Pico audio client sent to the connected speaker server. STT transcription, enrolled-face recognition and an end-to-end app assistant turn remain unverified; assistant API remains blocked by missing DB code. Project docs state HuBERT CC-BY-NC-4.0 and KemeTone Apache-2.0. InsightFace's official package docs state its pretrained models, including `buffalo_l`, are for non-commercial research use only; observe model licenses for any demonstration/distribution.

## 9. Database Structure

**CONFIRMED:** `backend/app/database.py` defines SQLite tables `sensor_readings`, `gps_history`, `events`, `alerts`, `devices`, and `settings`, with indexes and an additive `hdop` migration. The default configured path is `data/bracelet.sqlite3` (root-relative).

**PARTIAL:** Backend SQLite database `data/bracelet.sqlite3` is receiving Pico telemetry. Assistant package `app/database/` is integrated. SQLAlchemy 2.1.9 imports the four models; `init_db(":memory:")`, `_engine`, and `session_scope()` were confirmed in a direct in-memory API check. First live backend startup created `app/data/database/assistant.db` because the file was absent; no migration ran. Historical schema compatibility remains unknown because package source states it is contract-authored, not recovered engineer source.

## 10. Application Architecture

Flutter/Dart app entry: `mobile/lib/main.dart`; `app.dart` sets GoRouter navigation, Arabic/English localization and patient/caregiver routes. Riverpod providers call the centralized Dio `ApiClient` (`mobile/lib/core/networking/api_client.dart`). Data models are in `core/models/models.dart`; base URL and token persistence in `core/config/app_config.dart`; Android metadata/permissions in `mobile/android/app/src/main/AndroidManifest.xml`. Flutter/Dart/adb and Android SDK remain unavailable. APK archive inspection found Flutter assets/runtime, but no install, launch or source match was verified. The user's earlier report of the missing database error predates the recovery; the current backend returns assistant `core=true`.

Screens include onboarding/connect, patient home, recognition, reminders and memories; caregiver dashboard, people/enrollment, memories, reminders, hardware, alerts, settings, pronunciation, plus newly added live monitoring, GPS map, and camera stream source screens. No separate login/account service is present; local admin-token connection is the access model. The new Flutter source is not built or installed because Flutter/Dart/Android tools are unavailable.

### Application feature matrix

### Upgrade verification matrix (2026-12-02)

| Feature | Implemented in source | Operationally verified | Remaining issue |
|---|---|---|---|
| Heart rate | Existing Pico MAX30100 calculation + new caregiver display | Real latest payload exists; backend sensor endpoint HTTP 200 | Phone display not built; readings are prototype/non-diagnostic and freshness-gated |
| SpO2 | Existing MAX30100 calculation + new caregiver display | Real latest payload exists | Phone display not built; sensor value not clinically validated |
| MPU6050 | Existing m/s² and deg/s telemetry + new axes display | Real latest payload includes axes and per-sensor validity | Phone display not built; no invented activity classification |
| GPS map | New Flutter map marker from `last_valid_gps`, external maps action | Backend reports current no-fix and no saved valid coordinate | Cannot place a real marker until hardware obtains a valid fix; map not built |
| Live data refresh | 3-second sequential refresh with overlap guard and stale/offline states | Endpoints return HTTP 200 | Flutter runtime unverified |
| Voice recording | Existing WAV 16 kHz mono recorder, permission handling, recording/processing/speaking states | Not phone-tested | Need Android build/device interaction |
| STT | Existing HuBERT endpoint integration | Not invoked with actual phone microphone recording | Actual speech recording required; no phone logs available to isolate prior failure |
| Assistant response | Existing local assistant logic via text/audio routes | `/voice/text` returned HTTP 200, nonempty reply; test utterance classified `unknown` | This verifies text route only, not recognition quality on spoken Arabic |
| TTS | Existing KemeTone | Route returned audio URL; audio fetch HTTP 200, `audio/wav`, RIFF, 282,044 bytes | Audible quality/playback on phone not checked |
| Mobile audio playback | Existing authenticated just_audio URL player | Not phone-tested | Need Android build/device check |
| Continuous camera stream | New direct MJPEG screen with start/stop/reconnect; no video file saving | Camera status and stream HTTP 200; three JPEGs received | Sample rate ~0.16 fps and snapshot timed out; phone screen unbuilt |
| Face detection/identification | Existing pipeline; new optional 1 fps upload of stream frames and bbox/status overlay source | A real stream-frame recognition request returned HTTP 200 | Result classification could not be captured; stream performance and app rendering unverified |
| Mobile integration | New GoRouter routes from caregiver More | Not verified on device | Flutter, Dart and Android SDK/build commands absent |

| Application Feature | Implementation Found | Backend Dependency | Test Status | Issues |
|---|---|---|---|---|
| Patient/caregiver navigation | Yes, `app.dart` and feature screens | No for navigation; APIs for content | NOT TESTED (Flutter unavailable) | Widget tests exist but not run. |
| Connection setup/token storage/QR | Yes, `app_config.dart`, onboarding, secure storage | `/health`, assistant health | Backend API OK (phone user-reported) | Assistant health returns `core=true`; Flutter screen workflow not independently inspected. |
| Dashboard/status/alerts | Yes | assistant summary, hardware, alerts | BACKEND VERIFIED; MOBILE UI NOT BUILT | Authenticated hardware, sensors/latest, and alerts returned HTTP 200; periodic refresh in new screen is source-only. |
| People/photos enrollment | Yes | assistant people/photo endpoints | PARTIAL | People list GET returned HTTP 200; enrollment/photo calls not exercised. |
| Memories/verification | Yes | assistant memory endpoints | NOT VERIFIED | Database initialized; endpoints not individually exercised. |
| Reminders | Yes | assistant reminder endpoints/scheduler | PARTIAL | Reminder list GET returned HTTP 200; scheduler startup completed while enabled; firing/delivery not exercised. |
| Voice recording/assistant | Existing microphone UI plus text and WAV routes | `/assistant/voice/turn`, `/assistant/voice/text`, audio download | TEXT→assistant→TTS BACKEND PASS; microphone/STT/playback NOT VERIFIED | Text route returned HTTP 200, reply and `audio/wav`; authenticated WAV fetch was HTTP 200, 282,044 bytes, RIFF. No actual phone recording or playback was available. No phone logs exist to identify a mobile-specific failure. |
| Face recognition | Existing photo route; new live stream sampler at 1 frame/s | assistant face routes and camera | FRAME ROUTE HTTP 200; classification detail not captured | Live app not built; stream is slow/intermittent. Recognition sampling is optional, in-memory, and not auto-enrolling. |
| Location/map | New map and external map launch source; last-valid GPS contract | hardware endpoint `gps`, `last_valid_gps` | NO VALID FIX; UI NOT BUILT | `last_valid_gps` returned absent; app must show no-coordinate state. |
| Camera feed | New direct MJPEG viewer with reconnect/start/stop | ESP32 stream URL exposed by hardware response | DEVICE STREAM HTTP 200; MOBILE NOT BUILT | 3 frames in 19.34 seconds (~0.16 fps); later snapshot timed out. |
| Charts/history | No chart implementation found | Sensor/latest endpoints exist | NOT TESTED | No app sensor-history methods/screens found. |

## 11. Communication and Data Flow

1. Phone → backend `:8100`: HTTP JSON, multipart audio/image/photo uploads; `X-Admin-Token` header. API routes are under `/api/v1/assistant/*`, with other profile/alerts/hardware routes at `/api/v1/*`.
2. Pico → backend `:8100`: Wi-Fi HTTP/1.1 JSON POST with `X-Device-Token`; bounded in-memory retry queue. Routes include `/api/v1/sensors/measurements`, `/api/v1/gps`, `/api/v1/events/movement`, `/api/v1/devices/status`.
3. Backend → ESP32 camera: HTTP snapshot/status and MJPEG stream using configured URLs from the laptop app environment.
4. Laptop/Python → Pico: TCP PCM16 mono stream (configurable host/port, source default 5005) using `KTA1` framed header; separate from telemetry.
5. The mobile assistant calls the imported local voice/face modules in the backend (not the absent legacy 8101/8102 services). The live camera viewer connects directly from phone to the ESP32 MJPEG URL obtained from the hardware API; sampled JPEG bytes can be posted in memory to the existing recognition upload route.

## 12. API Endpoints

**CONFIRMED by route declarations in `backend/app/main.py` / `assistant_api.py`:**

| Method | Path | Auth | Purpose |
|---|---|---|---|
| GET | `/health` | public | Backend process health/config flag |
| POST | `/api/v1/sensors/measurements` | device | Store sensor readings |
| GET | `/api/v1/sensors/latest` | admin | Latest sensor payload |
| POST | `/api/v1/gps` | device | GPS update/geofence evaluation |
| POST | `/api/v1/events/movement` | device | Movement/fall event ingestion |
| POST | `/api/v1/devices/status` | device | Device component status |
| GET | `/api/v1/devices` | admin | Device status list |
| PUT/GET | `/api/v1/config/safe-zone` | admin | Safe-zone settings |
| PUT/GET | `/api/v1/profile` | admin | Patient guidance profile |
| GET | `/api/v1/alerts` | admin | Alert list |
| POST | `/api/v1/alerts/{id}/acknowledge` | admin | Acknowledge alert |
| POST | `/api/v1/camera/frame` | device | Forward image to legacy face service |
| POST | `/api/v1/guidance/turn` | admin | Forward guidance request to legacy voice service |
| WS | `/api/v1/live` | admin header | Live event updates |
| GET | `/api/v1/assistant/health`, `/summary`, `/hardware` | admin | App status and dashboard summaries |
| CRUD | `/api/v1/assistant/people*`, `/memories*`, `/reminders*` | admin | Caregiver data management |
| POST | `/api/v1/assistant/voice/turn`, `/voice/text` | admin | Voice input/text turn |
| POST | `/api/v1/assistant/face/recognize`, `/face/recognize-camera` | admin | Face identification |
| CRUD/POST | `/api/v1/assistant/pronunciation*` | admin | Pronunciation lexicon and preview |
| POST | `/api/v1/assistant/help` | admin | Create caregiver alert |

Route existence is not runtime verification. Contracts/models are in `backend/app/schemas.py` and request models in `assistant_api.py`.

## 13. Network and Port Configuration

- FastAPI: port 8100, `scripts/run_backend.ps1` binds `0.0.0.0` for LAN phone access.
- ESP32: HTTP default 80 and stream port 81; actual device IP is supplied by firmware at boot and app config uses `.env` URLs.
- Pico speaker TCP: source config `AUDIO_TCP_PORT=5005`, laptop target configured by `PICO_AUDIO_HOST`/`PICO_AUDIO_PORT`.
- Phone/backend inbound firewall: `Alzheimer Smart Bracelet Backend TCP 8100`, Allow, TCP 8100, Public profile, LocalSubnet remote scope, restricted to `.venv\\Scripts\\python.exe`. QR provisioning opens local HTML and needs no inbound port of its own.
- Legacy forwarding defaults: 8101 (face), 8102 (voice), absent in this package.
- Phone URL accepts a configured host URL; docs describe LAN or emulator `10.0.2.2` and USB reverse setup. Not tested in this environment.

## 14. Environment Variables and Configuration

Local `.env` and ignored `firmware/pico_w/device_secrets.py` / `firmware/esp32_cam/secrets.h` now exist. A device token and separate admin token were generated locally; backend and Pico device token match. Pico's existing Wi-Fi settings were preserved locally and used for camera config; values are not shown in this file or chat. Current laptop Wi-Fi host is `192.168.0.26`, Pico observed at `192.168.0.94`; phone URL `http://192.168.0.26:8100`. Wi-Fi remains Public. `scripts/connect_phone.ps1` checks and, if needed, elevates `scripts/ensure_phone_firewall.ps1` to maintain the inbound project rule for TCP 8100 on Public/LocalSubnet, restricted to the project Python executable. QR provisioning uses local HTML, so no separate inbound port is needed. Camera URL/IP variables remain unset pending camera startup. Cache location is `G:\CodexCache\Alzheimer_Assistant\`.

Other variables (names confirmed in templates/config): `BRACELET_DATABASE_PATH`, `BRACELET_REQUEST_TIMEOUT_SECONDS`, `BRACELET_MAX_CAMERA_IMAGE_BYTES`, `GEOFENCE_DEBOUNCE_COUNT`, `ALERT_DEDUPE_SECONDS`, `GPS_MAX_AGE_SECONDS`, `GPS_MAX_HDOP`, `FACE_SERVICE_URL`, `VOICE_SERVICE_URL`, `REMINDER_SCHEDULER`, `CAMERA_SOURCE`, `CAMERA_ENABLED`, `ESP32_CAM_IP`, `ESP32_CAM_STREAM_URL`, `ESP32_CAM_SNAPSHOT_URL`, `ESP32_CAM_STATUS_URL`, `CAMERA_TIMEOUT`, `CAMERA_RECONNECT_INTERVAL`, `STT_MODEL_ID`, `STT_DEVICE`, `STT_MAX_SECONDS`, `STT_CHUNK_SECONDS`, `TTS_MODEL_ID`, `TTS_MODEL_REVISION`, `TTS_DEVICE`, `TTS_SPEED`, `TTS_OUTPUT_DIR`, `KEMETONE_ESPEAK_LIB`, `KEMETONE_ESPEAK_DATA`, `AUDIO_OUTPUT`, `AUDIO_OUTPUT_DEVICE`, `AUDIO_INPUT_DEVICE`, `PICO_ENABLED`, `PICO_SERIAL_PORT`, `PICO_BAUD`, `PICO_AUDIO_HOST`, `PICO_AUDIO_PORT`, `PICO_AUDIO_RATE`, `PICO_AUDIO_TARGET_DBFS`, `PICO_TIMEOUT`, `PICO_RECONNECT_INTERVAL`, `GPS_ENABLED`, `GPS_STALE_SECONDS`, `HF_HOME`, `LOG_LEVEL`, `FACE_MATCH_THRESHOLD`, `FACE_AMBIGUITY_MARGIN`, `HARDWARE_TESTS`.

`mobile/lib/core/config/app_config.dart` uses optional Dart defines `API_BASE_URL` and `API_TOKEN`; runtime URL and token are stored separately in shared preferences and secure storage (with web fallback limitations). Local ignored `.env` and device config files are prepared; their secret values are deliberately excluded from this document. ESP32 camera URL/IP settings are configured in ignored `.env`; hardware API exposes the stream URL to the caregiver client.

## 15. Dependencies and Required Software

- Python dependencies are split between `app/requirements.txt` (NumPy, OpenCV, ONNX Runtime, InsightFace, SQLAlchemy, APScheduler, Transformers, Kokoro, audio and serial packages) and `backend/requirements.txt` (FastAPI, Uvicorn, Pydantic, HTTPX, multipart, segno, pytest). Documented target is Python 3.11; voice docs specify KemeTone/Kokoro Python 3.10–3.12.
- `scripts/setup.ps1` was changed to install CPU PyTorch (this laptop has no NVIDIA GPU) and then install both requirements files, `mpremote`, `esptool` into `.venv`. `app/requirements.txt` now requests `opencv-python` to match InsightFace instead of the conflicting headless distribution. Setup completed.
- Flutter dependencies are listed and locked in `mobile/pubspec.yaml` and `pubspec.lock`; Dart constraint is `^3.14.0`. Android uses Gradle wrapper 9.5.0 and Java/Kotlin target 17. Exact tool compatibility was not checked.
- Installed: Python 3.11.9 `.venv`; CPU PyTorch 2.15.0, FastAPI 0.165, Uvicorn 0.55, Pydantic 2.14, OpenCV 5.1, ONNX Runtime 1.32, InsightFace 2.1, Transformers 4.57.6, Kokoro 0.9.4, mpremote 1.29 and esptool 5.7.0. Models are cached locally on G: except InsightFace buffalo_l's default user-profile cache. Available hardware tools: Arduino CLI 1.6.0 / ESP32 core 4.0.0 and Pico on COM8. Flutter, Dart, adb and Android SDK are not installed/found in common paths.

## 16. Installation Instructions

**Executed on 2026-12-02:** from project root, `powershell -ExecutionPolicy Bypass -File scripts\setup.ps1` after changing the script to the CPU PyTorch index; then ` .\.venv\Scripts\python app\scripts\setup_models.py`. Packages went into `.venv`; model caches are local. No license bypass was performed.

Phone setup commands are documented in `mobile/README.md` but reference machine-specific paths on `D:`; Flutter is currently unavailable here. `scripts/connect_phone.ps1` maintains the scoped Public-profile firewall rule before showing the QR, with Windows administrator approval when the rule needs repair.

## 17. Startup Instructions

Backend is running from `powershell -File scripts\run_backend.ps1`, listening on `0.0.0.0:8100`. `/health` returns `ok`; authenticated assistant health returns `core=true`. Current backend API exposes sensor/hardware/alerts, and text→assistant→TTS was exercised successfully. The Pico sends Wi-Fi telemetry. ESP32 at `192.168.0.70` responds, though the MJPEG stream is slow and a snapshot timed out. AI modules load inside the backend; no separate AI process.

Documented Flutter commands and USB/LAN setup are in `mobile/README.md`; source execution remains blocked by absent Flutter/Android tools. User reports that the existing phone app reaches the backend; assistant health is now available and returns `core=true`.

## 18. How to Run the Complete System

**PARTIAL, not complete:** Backend process and sensor/device APIs are live; authenticated Pico sensor/hardware/alerts calls return HTTP 200. Assistant Core reports `core=true`; text assistant reply and WAV generation/download succeeded. App microphone/STT/playback remain unverified. Camera status and MJPEG are live but measured throughput is low; mobile stream source is not built. Current GPS has no valid fix. Human Pico speaker listening and Flutter UI remain unverified.

## 19. Testing Instructions

2026-12-03: `.venv\\Scripts\\python.exe -m pytest firmware\\pico_w\\tests -q` — 52 passed; Python syntax checks passed for changed firmware modules and both sensor drivers. These are host-side unit/integration tests using fakes and do not establish physical sensor, GPS, microphone, speaker, camera, or Pico runtime behavior. Backend, app, and mobile suites were not run for this firmware task.

## 20. Existing Test Results

Earlier audit run on 2026-12-02 with globally available Python 3.14 and cache provider disabled:

- `firmware/pico_w`: **49 passed** in 0.51 seconds. These are unit/integration-style tests with fakes; they do not prove hardware.
- `backend`: **FAIL during collection**; `tests/test_assistant_api.py` imports `database.db`, which is missing (`ModuleNotFoundError: No module named 'database'`).
- `app`: **FAIL during conftest loading**; `app/tests/conftest.py` imports the same missing `database.db`.
- Flutter analysis, build, widget and API tests: **BLOCKED**, tools unavailable.
- During the 2026-12-02 operational bring-up, no pytest or Flutter test suite was run. The 2026-12-03 Pico firmware suite passed; see the current test record above.

## 21. Hardware Verification Status

**Pico W: PARTIAL live verification.** Authenticated readings include calculated `heart_rate_bpm`/`spo2_percent`, validity flags, accelerometer m/s² and gyroscope deg/s axes; GPS telemetry currently reports no valid fix. Movement events are sent as `possible_fall`/`unusual_movement` without changing their conservative unconfirmed classifications. **ESP32-CAM:** live status/MJPEG responded as detailed above, but stream rate was low and snapshot timed out. No firmware was flashed during this upgrade.

## 22. Known Bugs and Issues

1. The integrated package is contract-derived, not the engineer's original schema. Historical table/data compatibility and migrations are unknown; no migrations were invented or run.
2. **Original source not found:** the Desktop legacy backend's `app/database.py` and `app/models.py` belong to its device/telemetry schema and are incompatible. The documented D: backup is unavailable. `MISSING_DATABASE_FILES.md` records the model/runtime contract and package provenance.
3. **Mobile tooling absent:** Flutter, Dart, adb and Android SDK not found. APK has Flutter archive structure but installation, launch and source match are unknown.
4. **Camera throughput unreliable:** MJPEG returned frames at low measured rate and a later snapshot timed out; investigate Wi-Fi/device load and confirm the live stream from a phone after building the updated Flutter app.
5. **Documented pending hardware issues:** intermittent I2C errors, outdoor GPS fix, and negative/lighting face-recognition evaluation.
6. Legacy forwarding services on ports 8101 and 8102 are not included.

## 23. Missing or Incomplete Features

- The engineer's original assistant database schema/migration history remains unavailable. The contract-derived package serves current imports, but should be reconciled against authoritative migration history before importing historical assistant data.
- Legacy face/voice microservices remain absent; local assistant routes are operational for voice text/TTS and face upload.
- New Flutter source adds monitoring, GPS map/external map launch, and continuous direct MJPEG with sampled recognition. It is not built or installed. There is no sensor-history chart or safe-zone editor.
- Current GPS has no valid fix. Camera FPS is low/intermittent. Physical phone UI, microphone recording, STT and audio playback are unverified.
- AI model files and local tokens/device credentials are prepared in ignored local configuration; do not copy them into documentation or chat.

## 24. Current Blockers

1. No current runtime import blocker remains. Request original schema/migration documentation when available and compare it with the integrated contract-derived package before importing historical assistant data.
2. Build the updated mobile source: install Flutter and Android SDK, run `flutter pub get` from `mobile/`, then `flutter run --dart-define=API_BASE_URL=http://192.168.0.26:8100` (configure admin token using the existing onboarding flow; never place it in source control). Flutter/Android tools were absent at this audit.
3. In caregiver mode use More → Live monitoring, Patient location, and Live camera. Enable face analysis only when the camera view is appropriate; frames are sampled in memory and not saved.
4. Obtain a valid GPS fix outdoors and verify live measurements on the phone. Investigate low camera throughput; the ESP32 is already running and was not reflashed.
5. Test actual microphone capture, Egyptian Arabic STT, and phone playback on the Android device; backend text/TTS was verified but is not proof of those phone-side stages.

## 25. Recommended Next Steps

1. Obtain authoritative schema/migration confirmation for the contract-derived package before importing historical assistant data; do not overwrite the current database.
2. Keep the Wi-Fi category Public; scan the existing QR from the phone on the same Wi-Fi and confirm the app screens now load assistant data.
3. Investigate the already-running ESP32 camera's poor MJPEG throughput and snapshot timeout; do not reflash without evidence of a firmware limitation.
4. Verify human speaker output, outdoor GPS fix, phone microphone/STT/playback, and live face behavior. Keep these physical checks distinct from software results.
5. Flutter and Android tools are needed to build/install the modified mobile source. The existing APK predates these source changes and was not modified.

## 26. Important File Paths

- `backend/app/main.py`, `backend/app/assistant_api.py`, `backend/app/database.py`, `backend/app/services.py`, `backend/app/schemas.py`
- `app/config/`, `app/assistant/`, `app/audio/`, `app/ai/`, `app/hardware/`, `app/memory/`, `app/reminders/`
- `app/database/__init__.py`, `app/database/db.py`, `app/database/models.py` (integrated contract-derived package)
- `mobile/lib/app.dart`, `mobile/lib/core/config/app_config.dart`, `mobile/lib/core/networking/api_client.dart`, `mobile/lib/features/`
- `firmware/pico_w/main.py`, `firmware/pico_w/config.py`, `firmware/pico_w/communication.py`, `firmware/pico_w/speaker.py`
- `firmware/esp32_cam/esp32_cam.ino`, `firmware/esp32_cam/camera_pins.h`
- `scripts/setup.ps1`, `scripts/run_backend.ps1`, `scripts/run_tests.ps1`, `scripts/connect_phone.ps1`
- `docs/ARCHITECTURE.md`, `docs/HARDWARE.md`, `docs/VOICE.md`, `mobile/README.md`
- `MISSING_DATABASE_FILES.md` (recovery search and exact engineer request)

## 27. Change History

- 2026-12-03 (physical-runtime sensor/backend/GPS follow-up): Reviewed the user-reported intermittent I2C errors against both register drivers and bus access; no concurrent I2C users or register transaction-size defects were found, so I2C0 pins, 100 kHz rate, and sensor registers were preserved. Increased MAX30100 FIFO burst limit from four to eight (bounded read), added overflow counting, retained last successful MPU/PPG readings with age/freshness, and limited movement updates to fresh MPU samples. Per-sensor recovery continues at a 10-second interval and does not reset a healthy peer. GPS output now distinguishes no UART bytes, incomplete NMEA, unparsed input, valid NMEA without fix, stale NMEA, and valid fix. The formatter TypeError was fixed and traceback is printed on each loop exception. Backend host `192.168.0.26`, port `8100`, `/api/v1/devices/status`, and device-token presence were checked without exposing secrets; the configured host matches the current laptop Wi-Fi address. The port initially had no listener; started the existing `scripts/run_backend.ps1` service, and LAN `/health` then returned `ok` with TCP 8100 reachable. Firmware suite: 52 passed and syntax checks passed; no new source was physically deployed. Modified: `firmware/pico_w/config.py`, `sensor_manager.py`, `drivers/max30100.py`, `gps_manager.py`, `main.py`, `communication.py`, `shell_monitor.py`, `tests/test_sensor_manager.py`, `tests/test_max30100.py`, `tests/test_gps_manager.py`, and `PROJECT_CONTEXT.md`.

- 2026-12-03 (integrated Pico Shell monitoring): Inspected `main.py`, sensor manager and MAX30100/MPU6050 drivers, GPS UART manager, movement processing, async backend communication, speaker server, and camera/audio boundaries. Updated the existing integrated entry point to poll GPS UART during each acquisition pass, retain GPS state for the existing five-second backend/USB schedule, and print a structured live report approximately once per second. The report uses current sensor-driver payloads and separates hardware status from Wi-Fi/backend state, queued records, last transport error, sensor freshness, GPS fix and last parsed NMEA age, and configured audio state. Added backend transport state tracking and an explicit `not_configured` microphone/voice status; no sensor drivers, pins, speaker playback behavior, camera architecture, or sensor processing were replaced. Fixed the integration test fake to implement the existing event enqueue interface. Ran the complete Pico firmware suite: 49 passed. Host tests use fakes; the updated source was not copied to the Pico and no physical hardware validation was performed. Modified files: `firmware/pico_w/main.py`, `firmware/pico_w/communication.py`, `firmware/pico_w/gps_manager.py`, new `firmware/pico_w/shell_monitor.py`, `firmware/pico_w/tests/test_main_integration.py`, and `PROJECT_CONTEXT.md`.

- 2026-12-02 (live monitoring, map, camera, voice and operational verification): Inspected Pico/MAX30100/MPU6050/GPS payloads, backend endpoints, Flutter networking/voice/audio flows, and ESP32 camera firmware. Added backend last-valid-GPS query/response without schema changes; added Flutter live monitoring (3-second guarded polling, valid/freshness handling), GPS map/external map action, direct MJPEG camera screen with reconnect and optional 1 fps in-memory recognition, routing, models, and map dependencies. Exposed the configured camera stream URL from hardware API. Surfaced server-side voice processing errors in patient reply UI. Gracefully stopped the one existing backend and restarted via `scripts/run_backend.ps1`; one listener remains on `0.0.0.0:8100`. Verified assistant health `core=true`, hardware/sensor/alert HTTP 200, voice text reply and downloadable RIFF WAV (200; 282,044 bytes), real camera status (OV3660), MJPEG response and three JPEG frames. The stream sample was slow (~0.16 fps over 19.34 s), a later snapshot timed out, GPS had no valid fix, and no captured live-frame face classification was available. No Flutter/Dart/Android tools were found; mobile source was not built or installed. No unit tests/static analysis, firmware uploads, network profile/firewall changes, or schema migration were made. Updated dependencies in `mobile/pubspec.yaml`; lockfile resolution is pending `flutter pub get` when Flutter is installed. Modified files: `PROJECT_CONTEXT.md`, `backend/app/database.py`, `backend/app/assistant_api.py`, `mobile/pubspec.yaml`, `mobile/lib/app.dart`, `mobile/lib/core/models/models.dart`, `mobile/lib/features/caregiver/more_screen.dart`, `mobile/lib/features/patient/patient_home_screen.dart`, and new `mobile/lib/features/hardware_status/live_monitoring_screen.dart`, `patient_map_screen.dart`, `live_camera_screen.dart`.

- 2026-12-02 (audit): Initial workspace audit/reference created. Pico tests: 49 passed; backend/app collection failed because `app/database/` was absent.
- 2026-12-02 (bring-up): Changed `scripts/setup.ps1` to CPU PyTorch and `app/requirements.txt` to avoid conflicting OpenCV variants. Created `.venv`, installed Python 3.11 app/backend/device dependencies, downloaded AI model weights, and loaded HuBERT/KemeTone on CPU. Prepared ignored `.env`, Pico and camera secret files with generated matched tokens; secrets are not recorded. Deployed current Pico runtime modules/drivers to COM8 without erasing; authenticated live telemetry/status returned 200. KemeTone clip was accepted by Pico speaker server. Started backend on `0.0.0.0:8100`; device API works while assistant core/scheduler are blocked by missing DB package. Arduino CLI compiled camera firmware; it was not flashed because no camera serial device was attached. Generated phone QR for `http://192.168.0.26:8100`; Public Wi-Fi profile blocks phone traffic. No firewall/profile settings or test suites were changed/run during bring-up.
- 2026-12-02 (phone firewall): Inspected Windows rules and found no project-specific TCP 8100 rule; unrelated Docker rules were left unchanged. Added `scripts/ensure_phone_firewall.ps1` to create/repair an inbound Allow rule restricted to TCP 8100, Public profile, LocalSubnet, and the project virtualenv Python executable. Updated `scripts/connect_phone.ps1` to check and elevate that setup when needed, and removed the stale Public-profile warning from `scripts/connect_phone.py`. QR provisioning opens a local HTML file and needs no additional inbound port. With the user's approval of the Windows administrator prompt, verified the saved PersistentStore rule: enabled, inbound, Allow, TCP, local port 8100, Public, RemoteAddress LocalSubnet, Program `C:\Users\alnour\Desktop\Alzheimer_Assistant\.venv\Scripts\python.exe`. Backend remains bound to `0.0.0.0:8100`; health returned `ok`. Wi-Fi category was not changed.
- 2026-12-02 (assistant database recovery): Traced every `database.db`/`database.models` import in app code, backend routes and test fixtures, and inspected related Desktop project copies. No compatible assistant package was found. The older backend copy contains a distinct Patient/device/telemetry schema and was not copied. Live assistant health still reports `core=false` with `ModuleNotFoundError: No module named 'database'`; backend/device APIs remain running. Added `MISSING_DATABASE_FILES.md` with the exact compatible package, models, functions, fields and migration/bootstrap files to request. Updated status to reflect the user's report that the phone connects and shows this error. No database was created, overwritten, or deleted; no tests, static analysis, or backend restart were run.
- 2026-12-02 (assistant database integration): Integrated the user-provided contract-derived package from `assistant_database_package/assistant_database_package/app/database` into `app/database/` after reviewing all model attributes and DB helper usages. All call-site fields and required helpers resolved; SQLAlchemy 2.1.9 and in-memory session scope worked. `app/data/database/assistant.db` was absent before startup, so no backup was needed. Gracefully stopped the single old backend, then started one fresh instance via `scripts/run_backend.ps1`. Assistant health returned `core=true`; authenticated people and reminders GET endpoints returned HTTP 200. `REMINDER_SCHEDULER=1` and the app's scheduler initialization path completed. Startup created a 45,056-byte assistant database with the four package tables; the file was new, not overwritten. The package is explicitly contract-authored, not original engineer source; migration/history compatibility, writes, reminder firing/delivery, voice/face operations, and Flutter UI flows remain unverified. No tests or Pico uploads were performed.
- 2026-12-02 (database package integration attempt): Inspected all requested current manager/config/backend sources and verified SQLAlchemy 2.1.9 is installed in `.venv`. The user-provided Downloads extract directory does not exist at the specified path and contains no files, so its fields/imports could not be assessed or copied. The configured `app/data/database/assistant.db` did not exist; no backup or initialization was performed. The running backend was not restarted. Live assistant health remains `core=false` with `ModuleNotFoundError: No module named 'database'`; main `/health` remains `ok` on `0.0.0.0:8100`. No tests, static analysis, dependencies, data, or Pico files were changed.
