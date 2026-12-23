import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from calibration import apply_calibration, calibrate
from gps_manager import parse_nmea
from movement_detection import MovementDetector
from drivers.max30100 import MAX30100
from drivers.mpu6050 import MPU6050


def test_calibration_bias_and_noise_rejection():
    rows = [{"ax": 0.1, "ay": -0.1, "az": 9.9, "gx": 1, "gy": 2, "gz": 3} for _ in range(20)]
    calibration = calibrate(rows)
    adjusted = apply_calibration(rows[0], calibration)
    assert abs(adjusted["ax"]) < 1e-9
    assert abs(adjusted["az"] - 9.80665) < 1e-9
    try:
        calibrate(rows[:3])
    except ValueError:
        pass
    else:
        raise AssertionError("small sample must be rejected")


def test_nmea_fix_and_invalid_checksum():
    # Valid checksum for this GGA sentence is intentionally calculated here.
    body = "GPGGA,123519,4807.038,N,01131.000,E,1,08,0.9,545.4,M,46.9,M,,"
    checksum = 0
    for char in body:
        checksum ^= ord(char)
    fix = parse_nmea("$" + body + "*%02X" % checksum)
    assert fix["fix_valid"] and fix["satellites"] == 8
    assert abs(fix["latitude"] - 48.1173) < 1e-4
    assert parse_nmea("$" + body + "*00") is None


def test_possible_fall_requires_impact_and_subsequent_stillness():
    detector = MovementDetector(impact_threshold_g=2.8, stillness_ms=1000)
    assert detector.update({"ax": 0, "ay": 0, "az": 30}, {"gx": 0, "gy": 0, "gz": 0}, 100) is None
    assert detector.update({"ax": 0, "ay": 0, "az": 9.8}, {"gx": 0, "gy": 0, "gz": 0}, 500) is None
    result = detector.update({"ax": 0, "ay": 0, "az": 9.8}, {"gx": 0, "gy": 0, "gz": 0}, 1200)
    assert result["event_type"] == "possible_fall" and result["details"]["classification"] == "unconfirmed"


def test_unusual_movement_requires_repeated_samples_and_is_unconfirmed():
    detector = MovementDetector(impact_threshold_g=5.0, movement_threshold_g=2.0)
    sample = {"ax": 0, "ay": 0, "az": 25}
    gyro = {"gx": 0, "gy": 0, "gz": 0}
    for now in range(5):
        event = detector.update(sample, gyro, now * 40)
    assert event["event_type"] == "unusual_movement"
    assert event["details"]["classification"] == "unconfirmed"


class FakeI2C:
    def __init__(self, values):
        self.values = values
        self.writes = []

    def readfrom_mem(self, address, register, count):
        value = self.values.get((address, register), bytes(count))
        return value[:count]

    def writeto_mem(self, address, register, payload):
        self.writes.append((address, register, payload))


def test_mpu6050_identity_and_scaled_axes():
    raw = bytearray(14)
    def set_i16(offset, value):
        if value < 0:
            value += 65536
        raw[offset:offset + 2] = bytes((value >> 8, value & 255))
    set_i16(0, 16384); set_i16(2, -16384); set_i16(4, 8192)
    set_i16(8, 131); set_i16(10, -262); set_i16(12, 0)
    bus = FakeI2C({(0x68, 0x75): b"\x68", (0x68, 0x3B): bytes(raw)})
    reading = MPU6050(bus).read()
    assert abs(reading["ax"] - 9.80665) < 1e-4
    assert abs(reading["ay"] + 9.80665) < 1e-4
    assert reading["gx"] == 1 and reading["gy"] == -2


def test_max30100_validates_identity_and_does_not_fake_vitals():
    class MaxI2C(FakeI2C):
        def readfrom_mem(self, address, register, count):
            if register == 0xFF:
                return b"\x11"
            if register == 0x03:
                return b"\x00"
            if register == 0x02:
                return b"\x01"
            if register == 0x04:
                return b"\x00"
            if register == 0x05:
                return bytes((0x12, 0x34, 0xAB, 0xCD))
            return bytes(count)

    sensor = MAX30100(MaxI2C({}))
    status = sensor.status(sensor.read_samples())
    assert status["raw_red"] == 0xABCD and status["raw_ir"] == 0x1234
    assert status["heart_rate_bpm"] is None and status["spo2_percent"] is None
