
"""Non-secret device settings."""

try:
    import device_secrets
except ImportError:
    device_secrets = None

WIFI_SSID = getattr(device_secrets, "WIFI_SSID", "") if device_secrets else ""
WIFI_PASSWORD = getattr(device_secrets, "WIFI_PASSWORD", "") if device_secrets else ""

DEVICE_TOKEN = getattr(device_secrets, "DEVICE_TOKEN", "") if device_secrets else ""
DEVICE_ID = getattr(device_secrets, "DEVICE_ID", "pico-w") if device_secrets else "pico-w"

BACKEND_HOST = getattr(device_secrets, "BACKEND_HOST", "") if device_secrets else ""
BACKEND_PORT = getattr(device_secrets, "BACKEND_PORT", 8100) if device_secrets else 8100

WIFI_TIMEOUT_MS = 15000
SENSOR_SAMPLE_INTERVAL_MS = 40
TELEMETRY_INTERVAL_MS = 1000

# Existing board wiring: I2C0 SDA GP4 and SCL GP5.
I2C_ID = 0
I2C_SDA_PIN = 4
I2C_SCL_PIN = 5
I2C_FREQUENCY = 100000
# MPU6050 AD0 selects 0x68 by default or 0x69 when wired high.
MPU6050_ADDRESS = getattr(device_secrets, "MPU6050_ADDRESS", 0x68) if device_secrets else 0x68
# Do not reuse coefficients from another sensor/algorithm. Add only after
# device-specific MAX30100 calibration; absent values keep SpO2 unavailable.
MAX30100_SPO2_CALIBRATION_A = getattr(device_secrets, "MAX30100_SPO2_CALIBRATION_A", None) if device_secrets else None
MAX30100_SPO2_CALIBRATION_B = getattr(device_secrets, "MAX30100_SPO2_CALIBRATION_B", None) if device_secrets else None
MAX30100_ADDRESS = 0x57
# Datasheet-supported 16-bit mode at 100 samples/s and 1.6 ms LED pulse.
# LED current code 0x3 is 11 mA typical per the MAX30100 datasheet; validate
# optical signal and breakout power on the physical device before use.
MAX30100_SAMPLE_RATE_HZ = 100
MAX30100_WINDOW_SECONDS = 5
MAX30100_RED_LED_CURRENT = 0x3
MAX30100_IR_LED_CURRENT = 0x3
# A bounded burst above the 100 Hz average of four samples per 40 ms loop lets
# the FIFO absorb scheduler/network jitter without an unbounded I2C drain.
MAX30100_FIFO_READ_LIMIT = 8

# Existing NEO-6M wiring: Pico TX GP8, Pico RX GP9.
GPS_UART_ID = 1
GPS_TX_PIN = 8
GPS_RX_PIN = 9
GPS_BAUDRATE = 9600

MOVEMENT_THRESHOLD_G = 2.4
FALL_IMPACT_THRESHOLD_G = 2.8
FALL_STILLNESS_MS = 3000
GPS_STALE_AFTER_MS = 10000

# --- Laptop voice-assistant link (added for the app in app/) -------------------
# GPS/status JSON lines are printed on USB serial for the laptop; no Wi-Fi needed.
USB_JSON_ENABLED = True

# Speaker: MAX98357A I2S amp. Wiring from the team's pin table (2026-11-28):
#   BCLK GP18 (shared with INMP441 SCK), LRC GP19 (shared with INMP441 WS), DIN GP21,
#   VIN -> VBUS (5 V), SD -> 3V3 (always on, left channel), GND -> GND.
# The INMP441 mic (SD GP20) shares BCLK/LRC, so mic capture and speaker playback cannot
# run at the same time on this wiring; the firmware only uses the speaker.
AUDIO_ENABLED = True    # tone + speech test played on the board 2026-11-28
I2S_ID = 0
I2S_SCK_PIN = 18        # amp BCLK
I2S_WS_PIN = 19         # amp LRC (= BCLK + 1)
I2S_SD_PIN = 21         # amp DIN
MAX30100_INT_PIN = 6    # reserved (sensor interrupt line)
MIC_SD_PIN = 20         # reserved (INMP441 data out)
I2S_BUFFER_BYTES = 32000  # 1 s Wi-Fi jitter buffer; speaker.py falls back to less if RAM is short
AUDIO_TCP_PORT = 5005
AUDIO_VOLUME_SHIFT = 0  # 1 = half amplitude, 2 = quarter ...
