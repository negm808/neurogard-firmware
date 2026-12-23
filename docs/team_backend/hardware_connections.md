> **Note (2026-11-28, single-folder delivery):** these documents come from the hardware team's
> project. In this folder `pico_firmware/` is `firmware/pico_w/` and the ESP32-CAM firmware used is
> `firmware/esp32_cam/` (HTTP snapshot/stream, hardware-validated). The old `vision-model`
> (YuNet/SFace) and `Voice-assistant` (Deepgram/Gemini) services were replaced by `app/`
> (InsightFace, HuBERT + KemeTone) and are not included; the backend returns 503 on the two
> endpoints that called them. Install/start with the scripts in `scripts/` (one `.venv`).

# Hardware connections and unresolved details

## Pico W baseline

| Module | Pico W connection | Verification notes |
|---|---|---|
| MPU6050 | I2C0 SDA GP4, SCL GP5 | Firmware checks address `0x68` and `WHO_AM_I`; some boards allow address `0x69`, but wiring/configuration must be confirmed. |
| MAX30100 | Shared I2C0 SDA GP4, SCL GP5 | Firmware checks address `0x57` and part ID `0x11`; each FIFO sample is 4 bytes (16-bit IR then 16-bit red). Pulse rate is experimental; SpO2 requires device-specific calibration values. |
| NEO-6M | UART1 TX GP8 → GPS RX; UART1 RX GP9 ← GPS TX | NMEA checksum and fix status are checked. Baud defaults to 9600 and must match the actual receiver configuration. |
| Wi-Fi | Pico W onboard radio | Uses configured local SSID and backend host; requires private LAN reachability. |
| MAX30100 INT | GP6 | Reserved. PART_ID read on the board = 0x11 (MAX30100), although the team pin table calls it MAX30102. |
| MAX98357A speaker amp | BCLK GP18, LRC GP19, DIN GP21, VIN→VBUS 5 V, SD→3V3 | `speaker.py`; I2S TX verified on the board (tone + 8.3 s speech clip streamed in real time). Enable with `AUDIO_ENABLED = True` after confirming the sound by ear. |
| INMP441 microphone | SCK GP18 + WS GP19 (shared with amp), SD GP20 | Not used: on this wiring the mic and amp share clock pins, so capture and playback cannot run together. |

MicroPython's RP2 quick reference documents I2C0's Pico defaults as SCL GP5 / SDA GP4 and UART1 mappings including GP8/GP9. The 3V3 rail and external sensor breakout voltage compatibility still need checking against the physical boards; MAX30100 silicon requires a 1.8 V analog supply and a 3.3 V LED supply, while breakout boards may add regulators/level shifting. Do not connect bare sensor IC rails based on this software table alone.

Verified on the physical board 2026-11-28: I2C scan found 0x68 and 0x57 on GP4/GP5;
NMEA received from the NEO-6M on UART1 GP8/GP9 at 9600 baud (no fix indoors).

**Speaker validated on the real hardware (2026-11-28):** laptop → Wi-Fi (phone hotspot, 2.4 GHz)
→ Pico W `speaker.py` → MAX98357A → speaker. KemeTone clips (7.2 s) played end-to-end, repeatedly,
in real time. Fix needed on the way: the team firmware leaves little RAM, so the first
version hit `MemoryError`; `speaker.py` now allocates its I2S (8 KB) and chunk buffers once.

**Observed I2C hiccups (hardware, not software):** occasional `OSError 5/110` reading MPU6050 /
MAX30100 — 1 per 20 s with no audio, 3 per 20 s during playback; the firmware re-detects the
sensors each time. Likely breadboard wiring/power noise. Suggested fixes: shorter I2C wires,
check SDA/SCL pull-ups, a 100–470 µF capacitor across the MAX98357A VIN/GND, solid common ground.

## ESP32-CAM

The actual camera board model and camera sensor have not been identified. The included source map is specifically conditional on an explicitly selected AI-Thinker board define and was derived from Espressif's `esp32-camera` example. Do not set that define until the physical board is confirmed. Power supply/current and USB-serial upload arrangement must also be checked against that board revision.

## Hardware references

- [MicroPython RP2 quick reference](https://docs.micropython.org/en/latest/rp2/quickref.html) documents Pico I2C, UART, Wi-Fi, and I2S APIs. I2S is described as a technical preview, so the audio interface remains unselected.
- [Raspberry Pi Pico W datasheet](https://datasheets.raspberrypi.com/picow/pico-w-datasheet.pdf) documents its 3.3 V regulator and board power rails.
- [Analog Devices MAX30100 product page and datasheet](https://www.analog.com/en/products/max30100.html) describes its I2C interface, registers, FIFO format and supply requirements.
- [Espressif esp32-camera source and examples](https://github.com/espressif/esp32-camera) contains board-specific camera pin maps and memory notes.

Pin maps, supply connections, and audio connections must be checked on the physical modules before deployment.
