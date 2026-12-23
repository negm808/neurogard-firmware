> **Note (2026-11-28, single-folder delivery):** these documents come from the hardware team's
> project. In this folder `pico_firmware/` is `firmware/pico_w/` and the ESP32-CAM firmware used is
> `firmware/esp32_cam/` (HTTP snapshot/stream, hardware-validated). The old `vision-model`
> (YuNet/SFace) and `Voice-assistant` (Deepgram/Gemini) services were replaced by `app/`
> (InsightFace, HuBERT + KemeTone) and are not included; the backend returns 503 on the two
> endpoints that called them. Install/start with the scripts in `scripts/` (one `.venv`).

# MAX30100 Migration Report

Date: 2026-11-24

## Summary

The active Pico W pulse sensor implementation now targets MAX30100. It no longer imports or instantiates MAX30102 code. The driver uses the MAX30100 datasheet identity, register map, configuration fields, and FIFO byte order. The shared I2C bus remains I2C0, SDA GP4, SCL GP5, at 100 kHz.

The implementation is host-tested with mocked I2C only. No Pico W or MAX30100 hardware was connected, so I2C detection, optical waveform quality, and sensor performance still require physical verification. Heart-rate output is experimental and not medically validated. SpO2 remains `None` unless MAX30100-specific coefficients are supplied; no coefficients have been invented or carried forward under the old generic names.

## Datasheet basis

Implementation was checked against the [Analog Devices MAX30100 datasheet](https://www.analog.com/media/en/technical-documentation/data-sheets/max30100.pdf):

- Seven-bit I2C address is `0x57`; the datasheet gives the write/read address bytes as `0xAE`/`0xAF`.
- PART_ID register is `0xFF`, expected value `0x11`.
- FIFO pointer/overflow/data registers are `0x02`, `0x03`, `0x04`, and `0x05`.
- MAX30100 FIFO is 16 entries. One SpO2 sample is four bytes: IR MSB, IR LSB, red MSB, red LSB. FIFO_DATA is a special register: each byte read stays at register `0x05`, while the FIFO read position advances after a complete sample. Raw words are 16-bit, not MAX30102 18-bit values.
- Mode register is `0x06`, SpO2 configuration is `0x07`, LED configuration is `0x09`. The driver selects SpO2 mode and 16-bit resolution at 100 samples/s with 1.6 ms pulses. The 100 sps + 1600 µs pair is permitted by the datasheet.
- LED current code `0x3` is listed as 11 mA typical for each LED. This is a configurable initial setting, not a hardware-validated optical/power choice.

## Changes

### Modified files

- `pico_firmware/config.py`: added MAX30100 address, sample rate, window, FIFO read limit, LED current settings and explicitly named MAX30100-only SpO2 calibration settings. Removed duplicate unused generic PPG rate/window constants. Existing I2C/UART settings were left unchanged.
- `pico_firmware/sensor_manager.py`: now imports/constructs `MAX30100`, uses its config, emits `max30100` status/valid fields, and reads the driver's bounded no-wait FIFO API. Initialization now skips a connected driver, so retrying an absent sensor does not reinitialize its healthy peer.
- `pico_firmware/tests/test_sensor_manager.py`: changed MAX model expectations and constructor fake, added regression test for independent sensor recovery.
- `pico_firmware/tests/test_firmware_logic.py`: tests MAX30100 identity and 16-bit FIFO parsing while retaining the MPU6050 tests.
- `README.md`, `docs/hardware_connections.md`, `docs/software_status.md`, `docs/testing.md`: updated active sensor model and technical notes.
- `docs/deployment.md`: documents MAX30100-specific calibration variable names and warns not to reuse other model coefficients.

### New files

- `pico_firmware/drivers/max30100.py`: standalone MicroPython driver, 16-bit FIFO parser, reset/config sequence, bounded FIFO reads, overflow recovery, signal quality checks, and experimental pulse estimator.
- `pico_firmware/tests/test_max30100.py`: mocked register/configuration, identity failure, FIFO byte order, overflow, estimator validity and I2C-error tests.
- `MAX30100_MIGRATION_REPORT.md`: this report.

### Removed files

- `pico_firmware/drivers/max30102.py`: removed so an obsolete driver cannot be selected accidentally.
- `pico_firmware/tests/test_max30102.py`: replaced with MAX30100-specific tests.

The old `CODEBASE_AUDIT_REPORT.md` intentionally remains a dated pre-migration audit snapshot; its MAX30102 statements describe the repository before this task. No active MAX30102 code/test references remain under `pico_firmware/`, README, or current hardware/deployment/testing docs. The old audit report is the only remaining MAX30102 reference and is historical, not active firmware documentation.

## Driver behavior and remaining limits

- Identity is rejected unless register `0xFF` reads `0x11`.
- Initialization resets the part, waits for reset self-clear, configures interrupt polling off, dual-channel SpO2 mode, 16-bit/100 sps settings, LED currents, clears FIFO pointers, then starts conversion.
- FIFO reads check overflow and pointer count, read at most the configured four samples per call, and do not wait for future samples. Overflow recovery stops conversions briefly while resetting pointers and restarts SpO2 mode.
- Each sample becomes `{"red": 16-bit, "ir": 16-bit}`. Existing telemetry names (`heart_rate_bpm`, `spo2_percent`, `pulse_sensor`, `valid`) remain compatible with the backend schema. The sensor validity key changes from `max30102` to `max30100` to reflect the actual component; backend `valid` is a boolean dictionary and accepts this key.
- The prior MAX30102 estimator's 18-bit limits were removed. The MAX30100 path validates 0–65535 samples, rejects zero DC, near-full-scale saturation, insufficient samples, weak/unstable pulse signals, implausible rates and irregular intervals. These cutoffs/algorithm remain heuristic and require signal/reference validation.
- The prior generic `SPO2_CALIBRATION_A/B` settings are no longer used. MAX30100-specific `MAX30100_SPO2_CALIBRATION_A/B` default to `None`, preventing accidental reuse. Even when supplied, the simple ratio formula is not clinical validation.
- If a MAX30102 unit is still physically connected, the new manager will reject it by PART_ID and report an identity/init error. Confirm the module marking and read ID `0x11` on hardware.

## Configuration and dependencies

No external Python library was added. The Pico implementation uses MicroPython `machine.I2C`, `machine.Pin`, and built-in `time`; the sensor driver is in-repository. MAX30100 settings in `pico_firmware/config.py`:

- `MAX30100_ADDRESS = 0x57`
- `MAX30100_SAMPLE_RATE_HZ = 100`
- `MAX30100_WINDOW_SECONDS = 5`
- `MAX30100_RED_LED_CURRENT = 0x3`
- `MAX30100_IR_LED_CURRENT = 0x3`
- `MAX30100_FIFO_READ_LIMIT = 4`
- `MAX30100_SPO2_CALIBRATION_A/B = None` unless device-specific values are deliberately added to local `device_secrets.py`

The existing bus configuration is I2C0 / GP4 SDA / GP5 SCL / 100000 Hz. Exact MicroPython build remains unpinned; use a current official Raspberry Pi Pico W MicroPython image and verify the shown APIs on the board.

## Tests actually run

From `pico_firmware/`, ran `python -m pytest -q` using host CPython 3.14:

- **36 passed**.
- This includes mocked MAX30100 I2C initialization, register configuration, PART_ID mismatch, FIFO parsing, overflow, estimator edge cases, independent sensor manager recovery, MPU6050 logic, and `main.py` logic tests.
- Pytest emitted an existing `pytest-asyncio` deprecation warning about unspecified default fixture loop scope.
- No test proves physical I2C communications, LED current, optical contact, or actual sample behavior on the Pico.

An AST syntax parse also passed for all 22 Python files under `pico_firmware/`. No packages were installed and no firmware was flashed.

## Physical verification required

On the actual Pico W, confirm the module marking is MAX30100, its breakout supports the selected supply and 3.3 V I2C logic, and bus pull-ups/wiring are safe. Verify scan sees `0x57`, PART_ID `0x11`, then observe changing red/IR raw samples with a finger placed as intended. Check FIFO overflow under normal execution and compare pulse-rate estimates to a reference. Do not treat SpO2 as available until MAX30100-specific calibration/validation exists.

## Pico W REPL verification commands

Connect Thonny to the Pico W REPL after copying `config.py` and `drivers/max30100.py`. With I2C pins as configured, run:

```python
from machine import I2C, Pin
from drivers.max30100 import MAX30100

i2c = I2C(0, sda=Pin(4), scl=Pin(5), freq=100000)
print([hex(address) for address in i2c.scan()])
print("PART_ID:", hex(i2c.readfrom_mem(0x57, 0xFF, 1)[0]))
sensor = MAX30100(i2c)
print(sensor.read_samples())
print(sensor.status())
```

Expected identity is address `0x57` and PART_ID `0x11`. The first `read_samples()` can return an empty list because no conversion may have completed yet. Run the last two lines again after a short interval; inspect `raw_red`, `raw_ir`, and `signal_quality`. Changing raw values and a usable signal require physical testing. If `scan()` omits `0x57`, do not instantiate the driver; check board identity, breakout power/logic, SDA/SCL, ground and pull-ups.
