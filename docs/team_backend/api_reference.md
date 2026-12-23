> **Note (2026-11-28, single-folder delivery):** these documents come from the hardware team's
> project. In this folder `pico_firmware/` is `firmware/pico_w/` and the ESP32-CAM firmware used is
> `firmware/esp32_cam/` (HTTP snapshot/stream, hardware-validated). The old `vision-model`
> (YuNet/SFace) and `Voice-assistant` (Deepgram/Gemini) services were replaced by `app/`
> (InsightFace, HuBERT + KemeTone) and are not included; the backend returns 503 on the two
> endpoints that called them. Install/start with the scripts in `scripts/` (one `.venv`).

# Backend API reference

Base URL: `http://<laptop-private-ip>:8100`. Device routes require
`X-Device-Token: <BRACELET_DEVICE_TOKEN>`. Profile, alert, safe-zone, latest-data,
and WebSocket routes require `X-Admin-Token: <BRACELET_ADMIN_TOKEN>`. Keep the
admin token off embedded devices. Face and Voice APIs remain on loopback ports
8101 and 8102.

| Method | Path | Notes |
|---|---|---|
| GET | `/health` | Backend status/configuration state |
| POST | `/api/v1/sensors/measurements` | Validated Pico sensor JSON |
| GET | `/api/v1/sensors/latest` | Latest reading |
| POST | `/api/v1/gps` | GPS history and geofence transition |
| POST | `/api/v1/events/movement` | Idempotent movement event ingestion |
| POST | `/api/v1/devices/status` | Device/component connection state |
| GET | `/api/v1/devices` | Known device states |
| PUT/GET | `/api/v1/config/safe-zone` | Safe-zone center, radius, hysteresis |
| PUT/GET | `/api/v1/profile` | Locally stored patient guidance profile |
| GET | `/api/v1/alerts?limit=100` | Alert history |
| POST | `/api/v1/alerts/{id}/acknowledge` | Acknowledge an alert |
| POST | `/api/v1/camera/frame` | Authenticated JPEG/PNG/WebP/BMP; forwarded to face API |
| POST | `/api/v1/guidance/turn` | Request voice from known profile/GPS context |
| WS | `/api/v1/live` | Local live sensor, GPS, alert, face and guidance events |

Sensor/GPS payloads include a device ID, sequence or timestamp where available,
validity fields, and values/units. GPS fixes with HDOP worse than the configured
limit or older than `GPS_MAX_AGE_SECONDS` are excluded from personalized
location guidance. Pico marks its cached GPS fix invalid after ten seconds
without a new NMEA sentence. If the Pico clock is unset, the backend uses
its own receive time. GPS coordinates are used only when `fix_valid` is true.

The API has no caregiver application or remote account system. Profile and
alert routes should remain on the laptop/local network until access controls for
any future client are designed.
