import math
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from drivers.max30100 import MAX30100


def signal(count=500, period=100, ir_dc=30000, red_dc=24000, amplitude=1500):
    return [{"ir": int(ir_dc + amplitude * math.sin(2 * math.pi * i / period)),
             "red": int(red_dc + amplitude * 0.5 * math.sin(2 * math.pi * i / period))}
            for i in range(count)]


def processor(samples):
    sensor = MAX30100.__new__(MAX30100)
    sensor.sample_rate_hz = 100
    sensor.window_samples = 500
    sensor.samples = samples
    sensor.last_estimate = {}
    sensor.samples_received = len(samples)
    sensor._last_processed_count = -1
    return sensor


class FakeI2C:
    def __init__(self, part=0x11, overflow=0, fifo=()):
        self.regs = {0xFF: part, 0x03: overflow, 0x02: len(fifo) & 0x0F, 0x04: 0}
        self.fifo = list(fifo)
        self.writes = []

    def readfrom_mem(self, address, register, count):
        assert address == 0x57
        if register == 0x05:
            if not self.fifo:
                return bytes(count)
            sample = self.fifo.pop(0)
            self.regs[0x04] = (self.regs.get(0x04, 0) + 1) & 0x0F
            return bytes(((sample["ir"] >> 8) & 255, sample["ir"] & 255,
                          (sample["red"] >> 8) & 255, sample["red"] & 255))
        value = self.regs.get(register, 0)
        return bytes((value,)) + bytes(max(0, count - 1))

    def writeto_mem(self, address, register, payload):
        assert address == 0x57
        value = payload[0]
        self.writes.append((register, value))
        self.regs[register] = 0 if register == 0x06 and value == 0x40 else value


def test_initialization_identity_register_configuration_and_fifo_reset():
    bus = FakeI2C()
    sensor = MAX30100(bus)
    assert sensor.address == 0x57
    assert (0x07, 0x47) in bus.writes  # 16-bit, 100 sps, 1600 us, dual channel
    assert (0x09, 0x33) in bus.writes  # red/IR LED current code 3
    assert (0x02, 0) in bus.writes and (0x03, 0) in bus.writes and (0x04, 0) in bus.writes
    assert bus.writes[-1] == (0x06, 0x03)  # enter SpO2 mode after configuration
    with pytest.raises(OSError, match="PART_ID"):
        MAX30100(FakeI2C(part=0x15))


def test_fifo_parses_max30100_ir_then_red_16_bit_sample():
    bus = FakeI2C()
    sensor = MAX30100(bus)
    bus.fifo = [{"ir": 0x1234, "red": 0xABCD}]
    bus.regs[0x02] = 1
    samples = sensor.read_samples()
    assert samples == [{"red": 0xABCD, "ir": 0x1234}]
    assert sensor.status()["raw_red"] == 0xABCD
    assert sensor.status()["raw_ir"] == 0x1234


def test_insufficient_samples_overflow_and_no_available_samples():
    sensor = MAX30100(FakeI2C())
    assert sensor.read_samples() == []
    assert sensor.estimate()["signal_quality"] == "insufficient_samples"
    overflow = MAX30100(FakeI2C())
    overflow.i2c.regs[0x03] = 1
    overflow.samples = signal()
    assert overflow.read_samples() == []
    assert overflow.samples == []
    assert overflow.last_estimate["signal_quality"] == "fifo_overflow"
    assert overflow.fifo_overflows == 1


def test_max30100_16_bit_pulse_estimate_and_invalid_or_unreliable_input():
    sensor = processor(signal())
    result = sensor.estimate()
    assert result["heart_rate_bpm"] == 60
    assert result["spo2_percent"] is None
    assert result["signal_quality"] == "pulse_valid_spo2_uncalibrated"
    assert sensor.estimate(110, 25)["spo2_percent"] is not None

    saturated = processor([{"ir": 65535, "red": 65535} for _ in range(500)])
    assert saturated.estimate()["signal_quality"] == "saturated"
    invalid = processor([{"ir": 65536, "red": 100} for _ in range(500)])
    assert invalid.estimate()["signal_quality"] == "invalid_samples"
    flat = processor([{"ir": 30000, "red": 24000} for _ in range(500)])
    assert flat.estimate()["heart_rate_bpm"] is None
    assert flat.last_estimate["signal_quality"] == "weak_or_unstable_pulse"


def test_register_read_errors_propagate():
    class BrokenI2C:
        def readfrom_mem(self, *_args):
            raise OSError("disconnected")

    with pytest.raises(OSError, match="disconnected"):
        MAX30100(BrokenI2C())
