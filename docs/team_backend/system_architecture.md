> **Note (2026-11-28, single-folder delivery):** these documents come from the hardware team's
> project. In this folder `pico_firmware/` is `firmware/pico_w/` and the ESP32-CAM firmware used is
> `firmware/esp32_cam/` (HTTP snapshot/stream, hardware-validated). The old `vision-model`
> (YuNet/SFace) and `Voice-assistant` (Deepgram/Gemini) services were replaced by `app/`
> (InsightFace, HuBERT + KemeTone) and are not included; the backend returns 503 on the two
> endpoints that called them. Install/start with the scripts in `scripts/` (one `.venv`).

# System architecture

```text
Pico W (MicroPython) ── JSON / HTTP + device token ─┐
                                                    ├─ Laptop backend (FastAPI + SQLite)
ESP32-CAM (Arduino) ── JPEG multipart + token ─────┘       │
                                                            ├─ Face Recognition (loopback API)
                                                            └─ Voice Assistant (loopback API)
```

The backend is the local coordinator; it does not load face or voice models.
Face recognition stays in `vision-model`, and voice processing stays in
`Voice-assistant`. The backend forwards camera uploads to `/api/face/recognize`
and calls `/v1/text/turn` for guidance. Confirmed geofence exit can trigger a
voice-assistant request asynchronously; response text is published to the
backend WebSocket. Audio playback on the Pico is not implemented because the
microphone, amplifier, speaker, codec/interface, wiring, and audio transport
have not been specified.

The backend stores sensor JSON, GPS history, movement events, alerts, device
status, safe-zone configuration, and the patient profile in its own SQLite
database. The existing face database remains separate and untouched. The
backend never stores face uploads or voice audio. Voice-provider handling and
retention follow the existing voice service configuration and provider terms.

Device data is protected with `X-Device-Token`. Run face and voice on loopback;
only the backend is reachable to boards on a trusted private Wi-Fi network.
Do not forward ports to the public internet. Device HTTP traffic is not TLS
encrypted; do not use an untrusted network. A production deployment needs
transport protection in addition to the local tokens.
