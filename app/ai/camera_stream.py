"""Background reader that keeps the latest frame and reconnects automatically."""
from __future__ import annotations

import logging
import threading
import time

import numpy as np

from ai.esp32_camera import ESP32Camera

log = logging.getLogger(__name__)


class CameraStream:
    def __init__(self, camera: ESP32Camera) -> None:
        self.camera = camera
        self._frame: np.ndarray | None = None
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self.connected = False

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._run, daemon=True, name="camera-reader")
        self._thread.start()

    def _run(self) -> None:
        s = self.camera.settings
        use_stream = bool(s.stream_url)
        while not self._stop.is_set():
            frame = self.camera.read_stream_frame() if use_stream else self.camera.read_snapshot()
            if frame is None:
                self.connected = False
                self._stop.wait(s.reconnect_interval)      # back off, then retry
                continue
            self.connected = True
            with self._lock:
                self._frame = frame
            if not use_stream:
                self._stop.wait(0.2)

    def latest_frame(self, max_age_s: float | None = None) -> np.ndarray | None:
        with self._lock:
            return None if self._frame is None else self._frame.copy()

    def stop(self) -> None:
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=self.camera.settings.timeout + 1)
        self.camera.close()
        self.connected = False
