"""Real ESP32-CAM client (HTTP snapshot + MJPEG stream). Returns OpenCV BGR frames.

HARDWARE VALIDATION PENDING: this code has not been run against a physical
ESP32-CAM. Endpoints/firmware are configured by the user, never assumed.
"""
from __future__ import annotations

import json
import logging
import socket
import urllib.request
from enum import Enum
from urllib.parse import urlparse

import cv2
import numpy as np

from config.camera_settings import CameraSettings

log = logging.getLogger(__name__)

NOT_CONNECTED_MSG = "ESP32-CAM is not connected. Camera functionality will be available after hardware setup."


class CameraStatus(str, Enum):
    DISABLED = "disabled"
    NOT_CONFIGURED = "not_configured"
    DISCONNECTED = "disconnected"
    CONNECTED = "connected"


def decode_jpeg(data: bytes) -> np.ndarray | None:
    arr = np.frombuffer(data, dtype=np.uint8)
    img = cv2.imdecode(arr, cv2.IMREAD_COLOR)   # BGR uint8
    return img


class ESP32Camera:
    def __init__(self, settings: CameraSettings) -> None:
        self.settings = settings
        self._stream = None
        self._buf = b""
        self.last_error = ""

    # ---- status / diagnostics ------------------------------------------
    def status(self) -> CameraStatus:
        if not self.settings.enabled:
            return CameraStatus.DISABLED
        if not self.settings.is_configured:
            return CameraStatus.NOT_CONFIGURED
        return CameraStatus.CONNECTED if self._stream is not None else CameraStatus.DISCONNECTED

    def test_connection(self) -> tuple[bool, str]:
        """Check that a frame can actually be fetched. Never raises."""
        if not self.settings.enabled:
            return False, "Camera is disabled (CAMERA_ENABLED=false)."
        problems = self.settings.validate()
        if problems:
            return False, " ".join(problems)
        frame = self.read_snapshot() if self.settings.snapshot_url else self.read_stream_frame()
        if frame is None:
            return False, f"{NOT_CONNECTED_MSG} ({self.last_error or 'no frame received'})"
        h, w = frame.shape[:2]
        return True, f"Received a {w}x{h} frame."

    @staticmethod
    def host_reachable(url: str, timeout: float) -> bool:
        p = urlparse(url)
        port = p.port or (443 if p.scheme == "https" else 80)
        try:
            with socket.create_connection((p.hostname, port), timeout=timeout):
                return True
        except OSError:
            return False

    def fetch_status(self) -> dict | None:
        """GET the firmware's JSON /status (sensor model, frame size, RSSI). None if unavailable."""
        url = self.settings.status_url
        if not url:
            self.last_error = "no status URL configured"
            return None
        try:
            with urllib.request.urlopen(url, timeout=self.settings.timeout) as r:
                data = json.loads(r.read().decode("utf-8"))
            return data if isinstance(data, dict) else None
        except Exception as exc:
            self.last_error = type(exc).__name__
            log.warning("Status request failed: %s", self.last_error)
            return None

    # ---- snapshot --------------------------------------------------------
    def read_snapshot(self) -> np.ndarray | None:
        url = self.settings.snapshot_url
        if not url:
            self.last_error = "no snapshot URL configured"
            return None
        try:
            with urllib.request.urlopen(url, timeout=self.settings.timeout) as r:
                frame = decode_jpeg(r.read())
            if frame is None:
                self.last_error = "response was not a decodable JPEG"
            return frame
        except Exception as exc:  # network errors are expected when hardware is absent
            self.last_error = type(exc).__name__
            log.warning("Snapshot failed: %s", self.last_error)
            return None

    # ---- MJPEG stream ----------------------------------------------------
    def open_stream(self) -> bool:
        self.close()
        try:
            self._stream = urllib.request.urlopen(self.settings.stream_url, timeout=self.settings.timeout)
            self._buf = b""
            return True
        except Exception as exc:
            self.last_error = type(exc).__name__
            self._stream = None
            return False

    def read_stream_frame(self) -> np.ndarray | None:
        if self._stream is None and not self.open_stream():
            return None
        try:
            while True:
                chunk = self._stream.read(4096)  # read timeout = CAMERA_TIMEOUT
                if not chunk:
                    raise ConnectionError("stream ended")
                self._buf += chunk
                start = self._buf.find(b"\xff\xd8")
                end = self._buf.find(b"\xff\xd9", start + 2) if start != -1 else -1
                if start != -1 and end != -1:
                    jpg, self._buf = self._buf[start:end + 2], self._buf[end + 2:]
                    frame = decode_jpeg(jpg)
                    if frame is not None:
                        return frame
                if len(self._buf) > 2_000_000:   # runaway buffer guard
                    self._buf = b""
        except Exception as exc:
            self.last_error = type(exc).__name__
            self.close()
            return None

    def close(self) -> None:
        if self._stream is not None:
            try:
                self._stream.close()
            except Exception:
                pass
        self._stream = None
        self._buf = b""
