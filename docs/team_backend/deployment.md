> **Note (2026-11-28, single-folder delivery):** these documents come from the hardware team's
> project. In this folder `pico_firmware/` is `firmware/pico_w/` and the ESP32-CAM firmware used is
> `firmware/esp32_cam/` (HTTP snapshot/stream, hardware-validated). The old `vision-model`
> (YuNet/SFace) and `Voice-assistant` (Deepgram/Gemini) services were replaced by `app/`
> (InsightFace, HuBERT + KemeTone) and are not included; the backend returns 503 on the two
> endpoints that called them. Install/start with the scripts in `scripts/` (one `.venv`).

# Windows and device deployment

## Laptop

1. Install Python 3.11 or newer and run `scripts/install.ps1`.
2. Copy `.env.example` to `.env`; replace the device and admin tokens with
   different long random values. Do not put Deepgram/Gemini values in source
   control. Keep provider keys in the existing `Voice-assistant/.env`.
3. On a trusted private Wi-Fi network, run `scripts/start_services.ps1`.
   Backend listens on port 8100 on local interfaces; face and voice stay on
   loopback ports 8101/8102. Permit inbound backend traffic only on the private
   Windows Firewall profile. Do not set router port forwarding.
4. Find the laptop's private Wi-Fi IPv4 address and configure that IP on both
   devices. Verify backend `/health`, face `/api/face/health`, and voice `/health`.
5. Run `scripts/stop_services.ps1` when finished.

The backend startup script launches the central API with the equivalent command
`python -m uvicorn app.main:app --host 0.0.0.0 --port 8100` from the `backend/`
directory. `0.0.0.0` makes port 8100 reachable on the laptop's LAN interfaces;
it is not the address a Pico should connect to. Find the laptop's IPv4 address
on the same private Wi-Fi and set that address as `BACKEND_HOST` on the Pico.
The firmware's configured POST paths are `/api/v1/sensors/measurements`,
`/api/v1/gps`, `/api/v1/events/movement`, and `/api/v1/devices/status`; the
backend defines all four and protects each with `X-Device-Token`, checked
against `BRACELET_DEVICE_TOKEN` from the root `.env` or process environment.

## Pico W

1. Install a current official MicroPython UF2 for Raspberry Pi Pico W and use
   Thonny to connect over USB.
2. Copy `main.py`, `config.py`, `calibration.py`, `calibrate_sensors.py`,
   `communication.py`, `gps_manager.py`, `movement_detection.py`,
   `sensor_manager.py`, `audio_interface.py`, `usb_link.py`, `speaker.py`, and the two driver modules under
   `drivers/` to the board; preserve the `drivers/` directory. Do not copy the
   host-only `tests/`. Copy `device_secrets.example.py` to board-only `device_secrets.py`;
   configure SSID, Wi-Fi password, laptop private IP, matching device token,
   and device ID.
   `config.py` imports those values from `device_secrets.py`; both files must
   be on the Pico filesystem root. `BACKEND_PORT` should remain `8100` unless
   the backend is deliberately started on another port. Never print or commit
   the real `device_secrets.py`.
   Keep `MPU6050_ADDRESS=0x68` unless its AD0 pin is wired high (then use
   `0x69`). SpO2 remains unavailable unless validated, device-specific
    `MAX30100_SPO2_CALIBRATION_A` and `MAX30100_SPO2_CALIBRATION_B` values are
    added to `device_secrets.py`; no defaults are provided. Do not reuse values
    calibrated for another sensor model or algorithm.
3. Confirm sensor module breakout voltage compatibility and I2C pull-ups before
   wiring. Upload `main.py` last. MicroPython runs `main.py` automatically at
   boot. Use Thonny's REPL to inspect sensor identity/status messages.
4. For MPU6050 calibration, keep the assembled board still and flat with +Z
   upward, open `calibrate_sensors.py` in Thonny, and run it manually. It saves
   `calibration.json` to the Pico filesystem. Repeat after changing the board
   mounting; verify the logged offsets before normal use.
5. The Pico JSON timestamp is null until a clock synchronization strategy is
   selected; the backend records server reception time.

### Laptop voice-assistant link (added 2026-11-28)
- `usb_link.py` prints one JSON line per GPS read and per status cycle on USB serial
  (`{"type": "gps", ...}`, `{"type": "status", ...}`); the laptop app
  `alzheimer_ai_assistant` reads them with `PICO_SERIAL_PORT` (e.g. COM3). Disable with
  `USB_JSON_ENABLED = False`.
- `speaker.py` receives 16-bit mono PCM over Wi-Fi TCP (port `AUDIO_TCP_PORT`) and plays it
  on the I2S amplifier (BCLK GP18, LRC GP19, DIN GP21; `AUDIO_ENABLED = True`).
  If the backend token/host are not set, the speaker joins Wi-Fi with just SSID/password.
- Live check on the real board (run from the laptop via `mpremote mount`, nothing copied):
  MPU6050 + MAX30100 connected, GPS and status JSON lines printed, KemeTone speech played
  on the speaker over Wi-Fi.

## ESP32-CAM

1. Identify the exact ESP32-CAM board and camera sensor. Do not compile the
   provided source until its matching pin map and power requirements are
   verified. The current conditional AI-Thinker pin map is not a claim about the
   user's board.
2. In Arduino IDE install/select a matching Espressif Arduino ESP32 core and
   camera board configuration. Copy `camera_config.example.h` to local
   `camera_config.h`; configure credentials and backend address.
3. Add the `BOARD_ESP32CAM_AITHINKER` build define only if that exact model is
   confirmed. Select its correct flash/PSRAM and upload mode from the board's
   documentation, compile, then upload over the verified USB-serial adapter.
4. Confirm `camera_init=ok`, Wi-Fi status, and backend frame receipts. These
   steps remain unverified because the camera model is unknown and no hardware
   is attached.

## Service communication

Pico sends JSON over Wi-Fi to the backend. ESP32-CAM sends authenticated JPEG
multipart requests directly to the backend. The backend forwards selected
images to Face Recognition and asks Voice Assistant to produce guidance. Voice
audio playback waits for a confirmed Pico audio interface and appropriate
memory/transport implementation.
