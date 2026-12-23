"""USB-serial link to the Raspberry Pi Pico W (GPS fixes + status).

IMPLEMENTED – NOT HARDWARE VALIDATED. The app keeps working when the Pico is absent:
status() reports "disconnected" and latest_gps() returns None. No data is simulated.
"""
from __future__ import annotations

import logging
import threading
import time
from dataclasses import dataclass

from config.hardware_settings import HardwareSettings
from hardware.protocol import command, parse_line

log = logging.getLogger(__name__)


@dataclass
class GPSFix:
    fix: bool
    lat: float | None
    lon: float | None
    sats: int | None
    hdop: float | None
    utc: str | None
    received_at: float          # host monotonic time

    def age(self, clock=time.monotonic) -> float:
        return clock() - self.received_at


class PicoLink:
    def __init__(self, settings: HardwareSettings, serial_factory=None, clock=time.monotonic) -> None:
        self.settings = settings
        self._serial_factory = serial_factory      # injected in tests (pyserial loop://)
        self._clock = clock
        self._ser = None
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self.connected = False
        self.last_error = ""
        self.last_status: dict = {}
        self._gps: GPSFix | None = None
        self.messages_received = 0

    # ---- connection ----------------------------------------------------------------
    def _open(self) -> bool:
        try:
            if self._serial_factory is not None:
                self._ser = self._serial_factory()
            else:
                import serial
                self._ser = serial.Serial(self.settings.pico_serial_port, self.settings.pico_baud,
                                          timeout=self.settings.pico_timeout)
            self.connected = True
            self.last_error = ""
            return True
        except Exception as exc:
            self.last_error = f"{type(exc).__name__}: {exc}"
            self._ser = None
            self.connected = False
            return False

    def close(self) -> None:
        with self._lock:
            if self._ser is not None:
                try:
                    self._ser.close()
                except Exception:
                    pass
            self._ser = None
            self.connected = False

    def start(self) -> None:
        if not self.settings.serial_configured:
            self.last_error = "; ".join(self.settings.validate()) or "Pico disabled (PICO_ENABLED=false)"
            return
        if self._thread and self._thread.is_alive():
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._run, daemon=True, name="pico-link")
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        self.close()
        if self._thread:
            self._thread.join(timeout=self.settings.pico_timeout + 1)

    def _run(self) -> None:
        while not self._stop.is_set():
            if self._ser is None and not self._open():
                self._stop.wait(self.settings.pico_reconnect_interval)
                continue
            try:
                line = self._ser.readline()
            except Exception as exc:          # unplugged -> SerialException
                self.last_error = f"{type(exc).__name__}: {exc}"
                log.warning("Pico serial error: %s", self.last_error)
                self.close()
                continue
            if line:
                self.handle_line(line)

    # ---- messages ----------------------------------------------------------------
    def handle_line(self, line: bytes | str) -> dict | None:
        msg = parse_line(line)
        if msg is None:
            return None
        self.messages_received += 1
        kind = msg.get("type")
        if kind == "gps":
            self._gps = GPSFix(bool(msg.get("fix")), _f(msg.get("lat")), _f(msg.get("lon")),
                               _i(msg.get("sats")), _f(msg.get("hdop")), msg.get("utc"), self._clock())
        elif kind == "status":
            self.last_status = msg
        elif kind == "log":
            log.info("Pico: %s", msg.get("msg"))
        return msg

    def send(self, cmd: str) -> bool:
        with self._lock:
            if self._ser is None:
                return False
            try:
                self._ser.write(command(cmd))
                return True
            except Exception as exc:
                self.last_error = f"{type(exc).__name__}: {exc}"
                return False

    def latest_gps(self) -> GPSFix | None:
        """Latest fix, or None if never received or older than GPS_STALE_SECONDS."""
        g = self._gps
        if g is None or g.age(self._clock) > self.settings.gps_stale_seconds:
            return None
        return g

    def status(self) -> str:
        if not self.settings.pico_enabled:
            return "disabled"
        if not self.settings.serial_configured:
            return "not configured"
        return "connected" if self.connected else "disconnected"


def _f(v) -> float | None:
    try:
        return None if v is None else float(v)
    except (TypeError, ValueError):
        return None


def _i(v) -> int | None:
    try:
        return None if v is None else int(v)
    except (TypeError, ValueError):
        return None
