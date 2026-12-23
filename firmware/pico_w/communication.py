"""Asynchronous HTTP client and bounded in-memory retry queue for MicroPython."""

import json
import network
import time
import uasyncio as asyncio

from config import BACKEND_HOST, BACKEND_PORT, DEVICE_ID, DEVICE_TOKEN, WIFI_PASSWORD, WIFI_SSID, WIFI_TIMEOUT_MS


class Communication:
    def __init__(self):
        self.wlan = network.WLAN(network.STA_IF)
        self.backend_host = BACKEND_HOST
        self.backend_port = BACKEND_PORT
        self.queue = []
        self.max_queue = 50
        self.last_wifi_state = None
        self.retry_delay_ms = 1000
        self.backend_state = "not_checked"
        self.last_backend_error = None
        self.last_backend_success_ms = None
        self.queue_drops = 0
        self.queue_coalesced = 0

    async def connect_wifi(self):
        if not WIFI_SSID or not WIFI_PASSWORD or not DEVICE_TOKEN:
            raise RuntimeError("Configure Wi-Fi SSID/password and device token in device_secrets.py")
        if not BACKEND_HOST or not 1 <= BACKEND_PORT <= 65535:
            raise RuntimeError("Configure BACKEND_HOST and BACKEND_PORT in device_secrets.py")
        self.wlan.active(True)
        if not self.wlan.isconnected():
            self.wlan.connect(WIFI_SSID, WIFI_PASSWORD)
            start = time.ticks_ms()
            while not self.wlan.isconnected() and time.ticks_diff(time.ticks_ms(), start) < WIFI_TIMEOUT_MS:
                await asyncio.sleep_ms(250)
        connected = self.wlan.isconnected()
        if connected != self.last_wifi_state:
            self.last_wifi_state = connected
            print("Wi-Fi connected" if connected else "Wi-Fi connection failed")
            self.send_status("wifi", connected)
        return connected

    def enqueue(self, path, payload):
        # Keep only the newest replaceable snapshot; stale sensor/GPS/status
        # records must not crowd out current readings during an outage.
        for index, queued in enumerate(self.queue):
            if queued[0] != path:
                continue
            same_component = (path != "/api/v1/devices/status" or
                              queued[1].get("component") == payload.get("component"))
            if same_component and path in ("/api/v1/sensors/measurements", "/api/v1/gps",
                                           "/api/v1/devices/status"):
                self.queue[index] = (path, payload)
                self.queue_coalesced += 1
                return True
        if len(self.queue) >= self.max_queue:
            # Retain events/status/GPS ahead of sensor history; the live local
            # reading remains in main.py even when no queue slot is available.
            if path == "/api/v1/sensors/measurements":
                self.queue_drops += 1
                return False
            remove_at = None
            for index, queued in enumerate(self.queue):
                if queued[0] == "/api/v1/sensors/measurements":
                    remove_at = index
                    break
            if remove_at is None:
                self.queue_drops += 1
                return False
            self.queue.pop(remove_at)
            self.queue_drops += 1
        self.queue.append((path, payload))
        return True

    async def _post(self, path, payload):
        if not self.wlan.isconnected() and not await self.connect_wifi():
            raise OSError("Wi-Fi is unavailable")
        body = json.dumps(payload).encode()
        reader = writer = None
        try:
            reader, writer = await asyncio.wait_for_ms(asyncio.open_connection(BACKEND_HOST, BACKEND_PORT), 5000)
            headers = ("POST %s HTTP/1.1\r\nHost: %s\r\nContent-Type: application/json\r\n"
                       "X-Device-Token: %s\r\nContent-Length: %d\r\nConnection: close\r\n\r\n") % (
                           path, BACKEND_HOST, DEVICE_TOKEN, len(body))
            writer.write(headers.encode() + body)
            await asyncio.wait_for_ms(writer.drain(), 5000)
            status_line = await asyncio.wait_for_ms(reader.readline(), 5000)
            status = status_line.split()
            if len(status) < 2:
                raise OSError("Malformed backend HTTP status line")
            try:
                status_code = int(status[1])
            except ValueError:
                raise OSError("Malformed backend HTTP status code")
            if status_code < 200 or status_code >= 300:
                # Do not log the response body: it may contain deployment details.
                raise OSError("Backend returned HTTP %d for %s" % (status_code, path))
            self.backend_state = "connected"
            self.last_backend_error = None
            self.last_backend_success_ms = time.ticks_ms()
        except Exception as exc:
            self.backend_state = "unavailable"
            self.last_backend_error = ("%s: %s" % (type(exc).__name__, str(exc)))[:96]
            raise
        finally:
            if writer:
                writer.close()
                try:
                    await asyncio.wait_for_ms(writer.wait_closed(), 1000)
                except Exception:
                    pass

    async def flush(self):
        while self.queue:
            path, payload = self.queue[0]
            try:
                await self._post(path, payload)
                self.queue.pop(0)
            except Exception as exc:
                print("Request failed for %s: %s; queued for retry" % (path, type(exc).__name__))
                break

    def send_sensor(self, payload):
        self.enqueue("/api/v1/sensors/measurements", payload)

    def send_gps(self, payload):
        self.enqueue("/api/v1/gps", payload)

    def send_status(self, component, connected, details=None):
        payload = {"device_id": DEVICE_ID, "component": component, "connected": connected,
                   "details": details or {}}
        self.enqueue("/api/v1/devices/status", payload)

    def send_event(self, payload):
        self.enqueue("/api/v1/events/movement", payload)
