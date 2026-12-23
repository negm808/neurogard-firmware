"""Host-side transport tests using MicroPython-compatible module fakes."""
import asyncio
import importlib
import sys
import types
from pathlib import Path

import pytest

FIRMWARE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(FIRMWARE))


class FakeWLAN:
    connected = True

    def __init__(self, *_args):
        self.active_state = False

    def active(self, value):
        self.active_state = value

    def isconnected(self):
        return self.connected

    def connect(self, _ssid, _password):
        pass


def load_client(monkeypatch, response=b"HTTP/1.1 200 OK\r\nContent-Length: 0\r\n\r\n", connect_error=None):
    config = types.ModuleType("config")
    config.BACKEND_HOST, config.BACKEND_PORT = "192.168.1.20", 8100
    config.DEVICE_ID, config.DEVICE_TOKEN = "test-pico", "test-token"
    config.WIFI_PASSWORD, config.WIFI_SSID = "secret", "network"
    config.WIFI_TIMEOUT_MS = 1
    network = types.ModuleType("network")
    network.STA_IF, network.WLAN = 0, FakeWLAN

    class Reader:
        async def readline(self):
            return response.split(b"\r\n", 1)[0] + b"\r\n"

    class Writer:
        def __init__(self):
            self.data = b""
            self.closed = False

        def write(self, data):
            self.data += data

        async def drain(self):
            pass

        def close(self):
            self.closed = True

        async def wait_closed(self):
            pass

    writer = Writer()

    async def open_connection(_host, _port):
        if connect_error:
            raise connect_error
        return Reader(), writer

    uasyncio = types.ModuleType("uasyncio")
    uasyncio.open_connection = open_connection
    uasyncio.wait_for_ms = lambda awaitable, _timeout: awaitable
    uasyncio.sleep_ms = lambda _ms: asyncio.sleep(0)
    ticks = [0]
    fake_time = types.ModuleType("time")
    fake_time.ticks_ms = lambda: ticks.__setitem__(0, ticks[0] + 250) or ticks[0]
    fake_time.ticks_diff = lambda current, start: current - start
    monkeypatch.setitem(sys.modules, "config", config)
    monkeypatch.setitem(sys.modules, "network", network)
    monkeypatch.setitem(sys.modules, "uasyncio", uasyncio)
    monkeypatch.setitem(sys.modules, "time", fake_time)
    sys.modules.pop("communication", None)
    return importlib.import_module("communication"), writer


def test_successful_request_builds_authenticated_http_and_closes(monkeypatch):
    client_module, writer = load_client(monkeypatch)
    client = client_module.Communication()
    asyncio.run(client._post("/api/v1/gps", {"device_id": "test-pico"}))
    request = writer.data.decode()
    headers, body = request.split("\r\n\r\n", 1)
    assert headers.startswith("POST /api/v1/gps HTTP/1.1")
    assert "X-Device-Token: test-token" in headers
    assert "Content-Length: %d" % len(body.encode()) in headers
    assert body == '{"device_id": "test-pico"}'
    assert writer.closed


def test_authentication_failure_keeps_request_queued(monkeypatch):
    client_module, _ = load_client(monkeypatch, b"HTTP/1.1 401 Unauthorized\r\n\r\n")
    client = client_module.Communication()
    client.enqueue("/api/v1/events/movement", {"event_id": "event-1"})
    asyncio.run(client.flush())
    assert any(item[0] == "/api/v1/events/movement" for item in client.queue)


def test_unavailable_backend_keeps_request_queued(monkeypatch):
    client_module, _ = load_client(monkeypatch, connect_error=OSError("unavailable"))
    client = client_module.Communication()
    client.enqueue("/api/v1/gps", {"device_id": "test-pico"})
    asyncio.run(client.flush())
    assert len(client.queue) == 1


def test_wifi_disconnection_does_not_remove_queued_request(monkeypatch):
    client_module, _ = load_client(monkeypatch)
    client = client_module.Communication()
    client.wlan.connected = False
    client.enqueue("/api/v1/events/movement", {"event_id": "event-1"})
    asyncio.run(client.flush())
    assert any(item[0] == "/api/v1/events/movement" for item in client.queue)


def test_full_queue_evicts_sensor_before_gps_or_event(monkeypatch):
    client_module, _ = load_client(monkeypatch)
    client = client_module.Communication()
    client.max_queue = 2
    client.enqueue("/api/v1/gps", {"n": 1})
    client.enqueue("/api/v1/sensors/measurements", {"n": 2})
    assert client.enqueue("/api/v1/events/movement", {"n": 3})
    assert [row[0] for row in client.queue] == ["/api/v1/gps", "/api/v1/events/movement"]


def test_offline_sensor_queue_keeps_only_newest_sample(monkeypatch):
    client_module, _ = load_client(monkeypatch)
    client = client_module.Communication()
    client.enqueue("/api/v1/sensors/measurements", {"sequence": 1})
    client.enqueue("/api/v1/sensors/measurements", {"sequence": 2})
    assert client.queue == [("/api/v1/sensors/measurements", {"sequence": 2})]
    assert client.queue_coalesced == 1

