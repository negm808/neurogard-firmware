# Architecture

> **2026-11-29: the Streamlit frontend was retired** after the Flutter app was verified on the phone
> (backup: `D:\dev_cache\backups\Alzheimer_Assistant_with_streamlit_20261129_125119`). The backend now
> also runs the reminder scheduler, and the pronunciation editor moved to the app.


```
Phone app (Flutter, mobile/) ── Wi-Fi ──► backend/ :8100 (/api/v1/assistant/*, scheduler) ─┐
  Dashboard · People · Enrollment ·   │
  Image Recognition · Memories ·      │        Laptop (Windows, Python 3.11 .venv)
  Reminders · Voice Assistant ·       │
  Camera Settings · Devices           ▼
                              ui/services.py  (process-wide singletons)
                                │      │        │           │
         ┌──────────────────────┘      │        │           └──────────────┐
         ▼                             ▼        ▼                          ▼
 assistant/voice_assistant.py   reminders/   ai/camera_stream.py     hardware/pico_link.py
   audio/stt_engine.py (HuBERT)  scheduler    ai/esp32_camera.py      hardware/pico_audio.py
   assistant/intents.py (rules)     │           │  HTTP/MJPEG              │ USB serial (JSON lines)
   assistant/responses.py ── DB ◄───┘           │  over Wi-Fi              │ Wi-Fi TCP (PCM16)
   audio/tts_engine.py                          ▼                          ▼
     └ KemeToneBackend → audio/kemetone_tts.py  ESP32-CAM (firmware/)    Pico W (firmware/pico_w)
   audio/audio_manager.py → host speakers | Pico                           ├ NEO-6M GPS (UART1)
                                                                           └ MAX98357A I2S → speaker
 database/ (SQLite, SQLAlchemy): people, face_embeddings, memories(verified), reminders, settings
```

## Module responsibilities
| Package | Role |
|---|---|
| `config/` | `settings.py` (paths, face thresholds), `camera_settings.py`, `voice_settings.py`, `hardware_settings.py` — all read `.env`, each has `validate()` |
| `ai/` | SCRFD detection, ArcFace embedding, cosine matching with Unknown/Ambiguous, ESP32-CAM client + reconnecting reader |
| `audio/` | `audio_io` (decode/mono/resample), `stt_engine` (HuBERT), `arabic_text` (normalisation, numbers/times → words, sentence split), `kemetone_tts`, `tts_engine` (backend chain KemeTone → Piper → espeak), `audio_manager` (cooldown gate, output routing) |
| `assistant/` | `intents` (rule-based Egyptian Arabic router), `responses` (replies from DB only), `voice_assistant` (pipeline + injected camera/recognizer/notifier) |
| `memory/`, `reminders/`, `database/` | Existing CRUD, verified-memory rule, recurrence + scheduler |
| `hardware/` | Host side of the Pico W link and audio stream; `protocol.py` defines the wire format |
| `firmware/esp32_cam/` | Minimal Arduino-ESP32 sketch (camera, Wi-Fi, /capture, /stream, /status) |
| `firmware/pico_w/` | MicroPython (team Pico W firmware): sensors, fall detection, GPS, Wi-Fi telemetry to `backend/`, plus `usb_link.py` and `speaker.py` for the app |
| `backend/` | FastAPI (port 8100): sensor/GPS/fall/geofence/alert APIs for the Pico, SQLite |

## Voice pipeline
`audio → load_audio (16 kHz mono float32) → HuBERT CTC → clean transcript → normalize_for_matching →
recognize_intent → responses (DB) → prepare_for_tts → split_sentences → EgyptianG2P → KModel → 24 kHz WAV
→ AudioManager.play (host | pico | none)`

## Safety rules (enforced in code and tested)
- Replies use only stored people/relationships, **verified** memories and caregiver reminders.
- Unknown face / missing data → the reply says it is unknown.
- Medication-advice questions are deflected; symptom reports are deflected and raise a dashboard alert.
- "Contact caregiver" posts a dashboard alert and says exactly that (no calls or SMS exist).
- The camera path uses only real ESP32-CAM frames; there is no mock camera.
