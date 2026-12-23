import importlib
import sys
import types
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


class FakeI2C:
    def __init__(self, *args, **kwargs):
        assert args[0] == 0
        assert kwargs["sda"].number == 4 and kwargs["scl"].number == 5
        self.present = {0x68}
        self.fail = False

    def scan(self):
        return list(self.present)

    def readfrom_mem(self, address, register, count):
        if self.fail:
            raise OSError("temporary disconnect")
        if register == 0x75:
            return b"\x68"
        return bytes(count)

    def writeto_mem(self, address, register, payload):
        if self.fail:
            raise OSError("temporary disconnect")


def test_sensor_manager_configures_i2c_and_recovers_after_disconnect(monkeypatch):
    import config
    assert config.MPU6050_ADDRESS == 0x68
    machine = types.ModuleType("machine")
    machine.I2C = FakeI2C
    machine.Pin = lambda number: types.SimpleNamespace(number=number)
    monkeypatch.setitem(sys.modules, "machine", machine)
    sys.modules.pop("sensor_manager", None)
    manager_module = importlib.import_module("sensor_manager")
    now = [100]
    monkeypatch.setattr(manager_module.time, "ticks_ms", lambda: now[0], raising=False)
    monkeypatch.setattr(manager_module.time, "ticks_diff", lambda current, then: current - then, raising=False)
    manager = manager_module.SensorManager()
    assert manager.initialize()["mpu6050"] == "connected"
    assert manager.status["max30100"] == "not_found"
    manager.i2c.fail = True
    result = manager.read("device", 1)
    assert result["valid"]["mpu6050"] is False
    assert manager.mpu is None
    manager.i2c.fail = False
    now[0] = 10100
    result = manager.read("device", 2)
    assert result["valid"]["mpu6050"] is True


def test_sensor_manager_retains_last_mpu_sample_and_marks_it_stale(monkeypatch):
    machine = types.ModuleType("machine")
    machine.I2C = FakeI2C
    machine.Pin = lambda number: types.SimpleNamespace(number=number)
    monkeypatch.setitem(sys.modules, "machine", machine)
    sys.modules.pop("sensor_manager", None)
    manager_module = importlib.import_module("sensor_manager")
    now = [100]
    monkeypatch.setattr(manager_module.time, "ticks_ms", lambda: now[0], raising=False)
    monkeypatch.setattr(manager_module.time, "ticks_diff", lambda current, then: current - then, raising=False)
    manager = manager_module.SensorManager()
    manager.initialize()
    fresh = manager.read("device", 1)
    assert fresh["fresh"]["mpu6050"] is True
    manager.i2c.fail = True
    now[0] = 250
    stale = manager.read("device", 2)
    assert stale["fresh"]["mpu6050"] is False
    assert stale["valid"]["mpu6050"] is False
    assert stale["acceleration_m_s2"] == fresh["acceleration_m_s2"]
    assert stale["sensor_age_ms"]["mpu6050"] == 150
    assert stale["sensor_status"]["mpu6050"] == "read_error"


def test_sensor_manager_publishes_only_valid_ppg_values(monkeypatch):
    machine = types.ModuleType("machine")
    machine.I2C = FakeI2C
    machine.Pin = lambda number: types.SimpleNamespace(number=number)
    monkeypatch.setitem(sys.modules, "machine", machine)
    sys.modules.pop("sensor_manager", None)
    manager_module = importlib.import_module("sensor_manager")
    now = [100]
    monkeypatch.setattr(manager_module.time, "ticks_ms", lambda: now[0], raising=False)
    monkeypatch.setattr(manager_module.time, "ticks_diff", lambda current, then: current - then, raising=False)

    class Pulse:
        def __init__(self, _i2c, _address, **_config):
            pass

        def read_samples(self):
            return [{"red": 100000, "ir": 120000}]

        def status(self, _samples, _a, _b):
            return {"connected": True, "signal_quality": "pulse_valid_spo2_uncalibrated",
                    "heart_rate_bpm": 72.0, "spo2_percent": None}

    manager_module.MAX30100 = Pulse
    manager = manager_module.SensorManager()
    manager.i2c.present.add(0x57)
    manager.initialize()
    result = manager.read("device", 1)
    assert result["heart_rate_bpm"] == 72.0
    assert result["spo2_percent"] is None
    assert result["valid"]["max30100"] is True


def test_recovery_does_not_reinitialize_connected_sensor_when_peer_is_missing(monkeypatch):
    machine = types.ModuleType("machine")
    machine.I2C = FakeI2C
    machine.Pin = lambda number: types.SimpleNamespace(number=number)
    monkeypatch.setitem(sys.modules, "machine", machine)
    sys.modules.pop("sensor_manager", None)
    manager_module = importlib.import_module("sensor_manager")
    now = [100]
    monkeypatch.setattr(manager_module.time, "ticks_ms", lambda: now[0], raising=False)
    monkeypatch.setattr(manager_module.time, "ticks_diff", lambda current, then: current - then, raising=False)
    counts = {"mpu": 0, "pulse": 0}

    class MPU:
        def __init__(self, *_args): counts["mpu"] += 1
        def read(self): return {"ax": 0, "ay": 0, "az": 9.8, "gx": 0, "gy": 0, "gz": 0}

    class Pulse:
        def __init__(self, *_args, **_kwargs): counts["pulse"] += 1

    manager_module.MPU6050 = MPU
    manager_module.MAX30100 = Pulse
    manager = manager_module.SensorManager()
    manager.initialize()
    assert manager.status["mpu6050"] == "connected"
    assert manager.status["max30100"] == "not_found"
    manager.i2c.present.add(0x57)
    now[0] = 10100
    manager.recover_if_needed(now[0])
    assert counts == {"mpu": 1, "pulse": 1}
    assert manager.status == {"mpu6050": "connected", "max30100": "connected"}


def test_max30100_identity_failure_does_not_block_mpu6050(monkeypatch):
    machine = types.ModuleType("machine")
    machine.I2C = FakeI2C
    machine.Pin = lambda number: types.SimpleNamespace(number=number)
    monkeypatch.setitem(sys.modules, "machine", machine)
    sys.modules.pop("sensor_manager", None)
    manager_module = importlib.import_module("sensor_manager")

    class BadPulse:
        def __init__(self, *_args, **_kwargs):
            raise OSError("MAX30100 PART_ID mismatch")

    manager_module.MAX30100 = BadPulse
    manager = manager_module.SensorManager()
    manager.i2c.present.add(0x57)
    status = manager.initialize()
    assert status["mpu6050"] == "connected"
    assert status["max30100"] == "identity_or_init_error"
    assert manager.mpu is not None
    assert manager.pulse is None

