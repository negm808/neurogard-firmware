import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from calibration import apply_calibration, calibrate
from drivers.mpu6050 import MPU6050


class FakeI2C:
    def __init__(self, identity=0x68, raw=None, fail=False):
        self.identity, self.raw, self.fail = identity, raw or bytes(14), fail
        self.writes = []

    def readfrom_mem(self, address, register, count):
        if self.fail:
            raise OSError("I2C disconnected")
        if register == 0x75:
            return self.identity if isinstance(self.identity, bytes) else bytes((self.identity,))
        if register == 0x3B:
            return self.raw[:count]
        return bytes(count)

    def writeto_mem(self, address, register, value):
        if self.fail:
            raise OSError("I2C disconnected")
        self.writes.append((address, register, value))


def raw_frame(values):
    raw = bytearray(14)
    for offset, value in zip((0, 2, 4, 8, 10, 12), values):
        encoded = value & 0xFFFF
        raw[offset:offset + 2] = bytes((encoded >> 8, encoded & 255))
    return bytes(raw)


def test_register_setup_signed_conversion_and_units():
    import config
    assert (config.I2C_ID, config.I2C_SDA_PIN, config.I2C_SCL_PIN) == (0, 4, 5)
    bus = FakeI2C(raw=raw_frame([16384, -16384, 8192, 131, -262, 0]))
    sensor = MPU6050(bus)
    result = sensor.read()
    assert result["ax"] == pytest.approx(9.80665)
    assert result["ay"] == pytest.approx(-9.80665)
    assert result["az"] == pytest.approx(4.903325)
    assert result["gx"] == pytest.approx(1)
    assert result["gy"] == pytest.approx(-2)
    assert [item[1] for item in bus.writes] == [0x6B, 0x1C, 0x1B, 0x1A]


def test_wrong_identity_invalid_address_and_i2c_errors_raise():
    with pytest.raises(OSError):
        MPU6050(FakeI2C(identity=0x70))
    with pytest.raises(ValueError):
        MPU6050(FakeI2C(), 0x70)
    sensor = MPU6050(FakeI2C())
    sensor.i2c.fail = True
    with pytest.raises(OSError):
        sensor.read()


def test_configured_alternate_0x69_identity_is_supported():
    sensor = MPU6050(FakeI2C(identity=0x69), 0x69)
    assert sensor.address == 0x69


def test_accelerometer_and_gyro_bias_calibration():
    samples = [{"ax": 0.1, "ay": -0.1, "az": 9.9, "gx": 1, "gy": 2, "gz": 3} for _ in range(20)]
    calibration = calibrate(samples)
    adjusted = apply_calibration(samples[0], calibration)
    assert adjusted["ax"] == pytest.approx(0)
    assert adjusted["az"] == pytest.approx(9.80665)
    assert adjusted["gx"] == pytest.approx(0)
    with pytest.raises(ValueError):
        calibrate(samples[:3])
    bad = list(samples)
    bad[0] = dict(bad[0], ax=float("nan"))
    with pytest.raises(ValueError):
        calibrate(bad)

