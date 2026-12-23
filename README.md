# Alzheimer Assistant — Memory Assistant + Pico W / ESP32-CAM devices

Assistive prototype for people with Alzheimer's disease. **Not a medical device:** it does
not diagnose, treat or recommend medication. Face data stays on this PC. Unknown or unclear
faces are reported as unknown, never guessed. Spoken answers come only from information a
caregiver entered and verified.

## What is in this folder
| Folder | What it is | Runs on |
|---|---|---|
| `mobile/` | **The application** (Flutter, Android): Patient mode (big mic, who is this?, reminders, memories, help) and Caregiver mode (dashboard, people + face photos, memories, reminders, pronunciation, devices, alerts) | Phone |
| `app/` | Core Python modules used by the backend: HuBERT STT, KemeTone TTS + Egyptian tashkeel, intents and safe replies, InsightFace recognition, people/memories/reminders (SQLite), ESP32-CAM and Pico clients | Laptop |
| `backend/` | Backend (FastAPI, port 8100): the API for the phone app (`/api/v1/assistant/*`), the reminder scheduler, and the sensor/GPS/fall/geofence/alert APIs used by the Pico | Laptop |
| `firmware/pico_w/` | Raspberry Pi Pico W firmware (MicroPython): MPU6050, MAX30100, NEO-6M GPS, fall detection, MAX98357A speaker, USB link to the app | Pico W |
| `firmware/esp32_cam/` | ESP32-CAM firmware (Arduino): Wi-Fi camera with `/capture`, `/stream`, `/status` | ESP32-CAM (OV3660) |
| `docs/` | Architecture, voice models, hardware (wiring, flashing, validation); `docs/team_backend/` = the team's original backend + device docs | — |
| `scripts/` | `setup.ps1`, `run_backend.ps1`, `run_tests.ps1` | Laptop |

```
 microphone ─► app: HuBERT (speech→text) ─► intent ─► answer from caregiver data ─► KemeTone (text→speech)
                    │                                                                     │ Wi-Fi
 ESP32-CAM ─Wi-Fi─► app: face recognition ("مين ده؟")                       Pico W ─► MAX98357A ─► speaker
 Pico W ──USB────► app: GPS / sensor status          Pico W ──Wi-Fi──► backend: sensors, falls, geofence, alerts
```

## Setup (Windows, Python 3.11)
```powershell
powershell -ExecutionPolicy Bypass -File scripts\setup.ps1
.\.venv\Scripts\python app\scripts\setup_models.py
```
Then edit `.env` (created from `.env.example`): camera URLs, Pico port/IP, backend tokens.
Device Wi-Fi goes in `firmware/esp32_cam/secrets.h` and the Pico's `device_secrets.py`
(copy the `.example` files). These files are never committed.

## Run
```powershell
powershell -File scripts\run_backend.ps1      # backend + reminders, port 8100
powershell -File scripts\run_tests.ps1
```
### Phone app (no USB needed)
1. **Install:** send `dist/memory_assistant.apk` to the phone (WhatsApp, Drive, Bluetooth…), open it, and
   allow "Install unknown apps" for that app when Android asks. (Building it yourself: `mobile/README.md`.)
2. **Same Wi-Fi:** phone and laptop on the same Wi-Fi. In Windows that Wi-Fi must be a **Private**
   network: the firewall rule for port 8100 allows Private networks only.
3. **Connect:** with the backend running, run `powershell -File scripts\connect_phone.ps1` on the laptop.
   A QR code opens; in the app tap **Connect → امسح الكود من اللاب** and point the camera at it.
   The QR contains the access token: don't share photos of it, and close the browser tab afterwards
   (the script already deletes the QR file). (Manual alternative: type the laptop address, e.g. `192.168.1.3:8100`, and
   `BRACELET_ADMIN_TOKEN` from `.env`.)
4. If the laptop's address changes later (new Wi-Fi), open **Settings → Connection** in the app and scan again.

Enroll a person straight from the camera:
`.\.venv\Scripts\python app\scripts\enroll_from_camera.py --name "سارة" --relationship Daughter`

## Status (2026-11-28)
| Part | Status |
|---|---|
| Speech-to-text (HuBERT Egyptian) | Works on GPU/CPU; not yet measured on real patient recordings |
| Text-to-speech (KemeTone) + Egyptian tashkeel | Works; voice and pronunciation approved by ear |
| Voice assistant (intents, safe answers) | Works; tested end-to-end with camera and speaker |
| Face recognition | Live camera: enrolled person recognised 5/5 and announced by voice. Pending: tests with non-enrolled people, other lighting |
| ESP32-CAM | Hardware-validated: OV3660, 640×480, ~4 fps stream |
| Pico W sensors + GPS | Hardware-validated (MPU6050, MAX30100, NEO-6M data). Pending: outdoor GPS fix; occasional I2C read errors (wiring/power) |
| Speaker (MAX98357A) | Hardware-validated: KemeTone speech over Wi-Fi, clear by ear |
| Backend | Software-tested; the two endpoints that used the removed old services return 503 |

Details: `docs/HARDWARE.md` (wiring, flashing, validation checklist), `docs/VOICE.md`, `docs/ARCHITECTURE.md`.

## Licenses of the AI models
HuBERT Egyptian STT: **CC-BY-NC-4.0 (non-commercial only)**. KemeTone: Apache-2.0.
InsightFace buffalo_l models: non-commercial research use.
