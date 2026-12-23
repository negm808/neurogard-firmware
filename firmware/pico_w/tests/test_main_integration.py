import asyncio
import importlib
import sys
import types
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


class StopLoop(Exception):
    pass


class FakeCommunication:
    instance = None

    def __init__(self):
        self.wlan = types.SimpleNamespace(isconnected=lambda: True)
        self.queue = []
        self.events = []
        FakeCommunication.instance = self

    def send_status(self, *args):
        self.queue.append(("status", args))

    def send_sensor(self, payload):
        self.queue.append(("sensor", payload))

    def send_gps(self, payload):
        self.queue.append(("gps", payload))

    def send_event(self, payload):
        self.events.append(payload)

    def send_event(self, payload):
        self.events.append(payload)


def load_main(monkeypatch, sensor_error=False):
    config = types.SimpleNamespace(
        DEVICE_ID="pico-test", FALL_IMPACT_THRESHOLD_G=2.8, FALL_STILLNESS_MS=3000,
        MOVEMENT_THRESHOLD_G=2.4, TELEMETRY_INTERVAL_MS=500, SENSOR_SAMPLE_INTERVAL_MS=40,
        USB_JSON_ENABLED=True, AUDIO_ENABLED=False,
    )
    monkeypatch.setitem(sys.modules, "config", config)
    monkeypatch.setitem(sys.modules, "calibration", types.SimpleNamespace(load_calibration=lambda _path: None))
    monkeypatch.setitem(sys.modules, "communication", types.SimpleNamespace(Communication=FakeCommunication))
    monkeypatch.setitem(sys.modules, "gps_manager", types.SimpleNamespace(
        GPSManager=lambda: types.SimpleNamespace(read=lambda: {"latitude": None, "longitude": None, "fix_valid": False})))
    monkeypatch.setitem(sys.modules, "movement_detection", types.SimpleNamespace(
        MovementDetector=lambda *_args: types.SimpleNamespace(
            update=lambda *_values: {"event_type": "possible_fall", "details": {"classification": "unconfirmed"}})))

    class Sensors:
        status = {"mpu6050": "connected"}

        def __init__(self, _calibration):
            pass

        def initialize(self):
            return self.status

        def read(self, _device_id, sequence):
            if sensor_error:
                raise OSError("simulated read failure")
            return {"device_id": "pico-test", "sequence": sequence,
                    "acceleration_m_s2": {"ax": 0, "ay": 0, "az": 9.8},
                    "gyroscope_deg_s": {"gx": 0, "gy": 0, "gz": 0}}

    monkeypatch.setitem(sys.modules, "sensor_manager", types.SimpleNamespace(SensorManager=Sensors))
    fake_asyncio = types.ModuleType("uasyncio")
    fake_asyncio.run = asyncio.run
    fake_asyncio.create_task = lambda coro: coro.close()

    async def stop_after_iteration(_milliseconds):
        raise StopLoop()

    fake_asyncio.sleep_ms = stop_after_iteration
    monkeypatch.setitem(sys.modules, "uasyncio", fake_asyncio)
    ticks = [0]
    fake_time = types.SimpleNamespace(
        ticks_ms=lambda: ticks.__setitem__(0, ticks[0] + 6000) or ticks[0],
        ticks_diff=lambda current, then: current - then,
    )
    monkeypatch.setitem(sys.modules, "time", fake_time)
    sys.modules.pop("main", None)
    return importlib.import_module("main")


def test_main_startup_enqueues_sensor_gps_and_backend_schema_event(monkeypatch):
    main = load_main(monkeypatch)
    try:
        asyncio.run(main.main())
    except StopLoop:
        pass
    communication = FakeCommunication.instance
    assert any(item[0] == "sensor" for item in communication.queue)
    assert any(item[0] == "gps" for item in communication.queue)
    assert communication.events[0]["device_id"] == "pico-test"
    assert communication.events[0]["event_id"].startswith("pico-test-")
    assert communication.events[0]["event_type"] == "possible_fall"
    assert isinstance(communication.events[0]["details"], dict)


def test_main_recovers_from_sensor_read_exception(monkeypatch):
    main = load_main(monkeypatch, sensor_error=True)
    try:
        asyncio.run(main.main())
    except StopLoop:
        pass
    communication = FakeCommunication.instance
    assert communication.events == []
    assert not any(item[0] == "sensor" for item in communication.queue)


def test_main_prints_usb_gps_json_for_laptop(monkeypatch, capsys):
    import json
    main = load_main(monkeypatch)
    try:
        asyncio.run(main.main())
    except StopLoop:
        pass
    output = capsys.readouterr().out
    lines = [json.loads(l) for l in output.splitlines() if l.startswith("{")]
    kinds = [m["type"] for m in lines]
    assert "status" in kinds and "gps" in kinds
    assert "Alzheimer Bracelet | live" in output
    assert "ax=+0.00, ay=+0.00, az=+9.80" in output
    assert "gyro[gx=+0.00, gy=+0.00, gz=+0.00]" in output
    assert "mic/voice pipeline=not_configured" in output
    gps = next(m for m in lines if m["type"] == "gps")
    assert gps["fix"] is False and gps["lat"] is None
