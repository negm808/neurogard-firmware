# Hardware setup

> Status per device is in each section and in the checklist at the end.
> Originally: **Every item here was IMPLEMENTED – NOT HARDWARE VALIDATED.** No device was connected while
> the code was written. Do not rely on any of it until the checklist at the end passes.

## 1. ESP32-CAM (+ ESP32-CAM-MB programmer, OV3660 ribbon)

**Hardware-validated 2026-11-28.** Chip ESP32-D0WD-V3, 4 MB flash, PSRAM present; the sensor
reports **OV3660 (PID 0x3660)**. Built with arduino-cli 1.6.0 + esp32 core 4.0.0, board
`esp32:esp32:esp32cam`, `PartitionScheme=huge_app` (1.09 MB, 34 %). Flashed over the MB board's
USB-serial (FTDI FT232, COM4) — auto-reset works, no buttons needed. On the phone hotspot:
`/status` OK, 640×480 JPEG snapshots, MJPEG stream ~4 fps, live frames go through the face
pipeline (a real face detected at score 0.85, reported Unknown with an empty gallery).
Notes: opening the serial monitor resets the board; a Samsung hotspot rejected it at first
(disconnect reason 3) until its hotspot settings were changed. The firmware now prints the
Wi-Fi disconnect reason and whether the SSID is visible.

Build/flash from PowerShell (System32 must be on PATH for the esp32 build scripts):
```powershell
D:\dev_cache\arduino\bin\arduino-cli.exe --config-file D:\dev_cache\arduino\arduino-cli.yaml compile -b esp32:esp32:esp32cam:PartitionScheme=huge_app --output-dir D:\dev_cache\arduino\build_esp32cam firmware\esp32_cam
D:\dev_cache\arduino\bin\arduino-cli.exe --config-file D:\dev_cache\arduino\arduino-cli.yaml upload -p COM4 -b esp32:esp32:esp32cam:PartitionScheme=huge_app --input-dir D:\dev_cache\arduino\build_esp32cam
```

**Firmware:** `firmware/esp32_cam/esp32_cam.ino` — camera init, Wi-Fi, `/capture` (JPEG),
`:81/stream` (MJPEG), `/status` (JSON incl. the detected sensor).

1. Arduino IDE → Boards Manager → install **esp32 by Espressif Systems**.
2. `camera_pins.h` (official AI-Thinker map) is included. The board in the photos is the
   AI-Thinker layout on an ESP32-CAM-MB, with an OV3660 ribbon — identified visually.
3. (Nothing to change unless you swap the camera board.)
4. Copy `secrets.h.example` → `secrets.h`, fill in Wi-Fi (2.4 GHz only).
5. Tools: Board **AI Thinker ESP32-CAM**, PSRAM **Enabled**, Partition *Huge APP*. Plug the
   ESP32-CAM onto the MB board, select its COM port, Upload. (If upload fails, hold IO0/BOOT while
   pressing RST.)
6. Serial Monitor @115200 prints the sensor (`OV3660` / `OV2640`, PID) and the three URLs.
   Confirm it says **OV3660** — the flex cable marking alone does not prove the sensor.
7. Put the URLs in `.env` (`ESP32_CAM_SNAPSHOT_URL`, `ESP32_CAM_STREAM_URL`, `ESP32_CAM_STATUS_URL`)
   and run `python scripts\camera_test.py --save frame.jpg`.

Power: the ESP32-CAM needs a solid 5 V ≥ 1 A (brown-outs cause resets/"camera init failed").

## 2. Raspberry Pi Pico W (MicroPython)

> **Firmware:** `firmware/pico_w` = the team's Pico W firmware (MPU6050/MAX30100 sensors,
> fall detection, Wi-Fi telemetry to `backend/`) extended with `usb_link.py` (GPS/status JSON on
> USB for the app) and `speaker.py` (I2S speaker server). This is what runs on the board.
> Host settings: `PICO_ENABLED=true`, `PICO_SERIAL_PORT=COM3`.
Responsibilities: read the NEO-6M GPS and report it over USB serial; receive TTS audio over
Wi-Fi and play it on the MAX98357A.

### Wiring (from the team project, checked on the real board 2026-11-28)
| Module | Pico W | Status |
|---|---|---|
| MPU6050 | I2C0 SDA GP4, SCL GP5 (addr 0x68) | ✅ answered I2C scan |
| MAX30100 | same I2C0 bus (addr 0x57) | ✅ answered I2C scan |
| NEO-6M GPS TX → | GP9 (UART1 RX) | ✅ NMEA received at 9600 baud |
| NEO-6M GPS RX ← | GP8 (UART1 TX) | wired per project docs |
| MAX30100 INT | GP6 (reserved) | chip ID read on the board: PART_ID 0x11 = **MAX30100** (the team table says MAX30102 — the chip says otherwise) |
| MAX98357A BCLK / LRC / DIN | GP18 / GP19 / GP21 · VIN→VBUS (5 V) · SD→3V3 | ✅ I2S TX ran on the board: test tone + 8.3 s KemeTone clip streamed in real time (audible quality to be confirmed by ear) |
| INMP441 mic SCK / WS / SD | GP18 / GP19 (shared with amp) / GP20 | not used — shares the clock pins, so mic and speaker can't run at the same time; speech input uses the laptop mic |
| Speaker | amp OUT+ / OUT− screw terminal only | |

A standalone GPS reader ran on the real board through `mpremote mount`
(no files copied): sentences parsed, 0 checksum errors, "no fix" reported correctly indoors.
Put the antenna near a window / outdoors for a first fix (cold start can take several minutes).

**Speaker validated on the real hardware (2026-11-28):** laptop → Wi-Fi (phone hotspot, 2.4 GHz)
→ Pico W `speaker.py` → MAX98357A → speaker. KemeTone clips (7.2 s) played end-to-end, repeatedly,
in real time. Fix needed on the way: the team firmware leaves little RAM, so the first
version hit `MemoryError`; `speaker.py` now allocates its I2S (8 KB) and chunk buffers once.

**Speaker tuning (2026-11-28, second listening test):** the first Wi-Fi version had dropouts
(7.3 s of audio took up to 16.4 s on the phone hotspot → crackling) and was quiet (KemeTone speech
≈ −23 dBFS RMS, peak 0.5). Fixes: the Pico reserves a 1 s I2S jitter buffer at boot
(`I2S_BUFFER_BYTES = 32000`, falls back if RAM is short; ~84 KB stays free) and the laptop raises
speech to `PICO_AUDIO_TARGET_DBFS` (−16 default) with a soft limiter, plus 0.15 s / 0.3 s silence
padding. Compared by ear at −23 / −16 / −12 dBFS: **−16 chosen**, no dropouts.
Louder still needs hardware: MAX98357A GAIN pin to GND = 12 dB, 100 kΩ to GND = 15 dB (now
unconnected = 9 dB); power the amp from the battery 5 V rail with a 470 µF capacitor at VIN.

**Observed I2C hiccups (hardware, not software):** occasional `OSError 5/110` reading MPU6050 /
MAX30100 — 1 per 20 s with no audio, 3 per 20 s during playback; the firmware re-detects the
sensors each time. Likely breadboard wiring/power noise. Suggested fixes: shorter I2C wires,
check SDA/SCL pull-ups, a 100–470 µF capacitor across the MAX98357A VIN/GND, solid common ground.

Voltage notes: all Pico GPIO are 3.3 V and not 5 V tolerant. Both modules above drive the Pico
only with 3.3 V signals. Do not power the speaker from a GPIO.

### Flashing
1. Hold BOOTSEL, plug in, copy the official MicroPython **Pico W** UF2 to the RPI-RP2 drive.
2. `pip install mpremote`, then from `firmware/pico_w/` (see also `docs/team_backend/deployment.md`):
   ```powershell
   mpremote mkdir :lib
   mpremote cp config.py main.py : ; mpremote cp lib\nmea.py lib\gps_manager.py lib\audio_player.py :lib/
   ```
3. Optional Wi-Fi (for the speaker): copy `secrets.example.py` → `secrets.py`, fill it,
   `mpremote cp secrets.py :`.
4. `mpremote` (REPL) and reset: you should see JSON lines `{"type": "status", ...}` and
   `{"type": "gps", ...}`. Indoors the NEO-6M usually needs a window/outdoors for a first fix
   (cold start can take minutes; the blue LED blinks once a fix is obtained).

### Host side (`.env`)
```
PICO_ENABLED=true
PICO_SERIAL_PORT=COM5          # Device Manager → Ports
PICO_AUDIO_HOST=192.168.x.y    # printed by the Pico ("Wi-Fi connected, IP …")
AUDIO_OUTPUT=pico              # route TTS to the MAX98357A
```
Close any `mpremote`/Thonny session first — only one program can own the COM port.

## 3. Speaker decision
The speaker is driven by a MAX98357A I2S amplifier, which needs an I2S source; the laptop has
none, so the Pico W supplies I2S and the laptop streams PCM over Wi-Fi (`AUDIO_OUTPUT=pico`).
For bench testing, `AUDIO_OUTPUT=host` plays through the laptop speakers instead.

## Validation checklist (pending)
- [x] ESP32-CAM boots, serial shows sensor = OV3660, `/status` reachable
- [x] `scripts/camera_test.py`: 640×480, 30/30 frames, ~4 fps
- [ ] Unplug/replug camera: the app's Devices screen shows disconnected → connected
- [x] Face detected in live camera frames (score 0.85)
- [x] Enrolled from live camera (`scripts/enroll_from_camera.py`, 8 shots) and recognised in 5/5
      live tests (similarity 0.70–0.81); "مين ده؟" → «ده <الاسم>، ابنك.» spoken by KemeTone in 0.8–2.1 s
- [ ] Negative test: other / non-enrolled people must come out Unknown; different lighting and distances
- [x] Pico wiring checked: I2C sensors, GPS UART, I2S speaker (2026-11-28)
- [x] Pico status + GPS JSON read by the app over COM3
- [ ] Outdoor GPS fix with sane coordinates
- [x] KemeTone plays on the Pico speaker over Wi-Fi
- [x] Sound judged clear by ear by the project owner (2026-11-28, full volume)
- [ ] Fix occasional I2C read errors (wiring/power)
- [ ] `HARDWARE_TESTS=1 pytest -m hardware` passes
