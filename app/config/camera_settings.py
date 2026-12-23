"""ESP32-CAM configuration. Nothing is hardcoded; all values come from .env."""
from __future__ import annotations

import os
from dataclasses import dataclass
from urllib.parse import urlparse

from dotenv import load_dotenv

from config.settings import BASE_DIR

load_dotenv(BASE_DIR / ".env")


def _bool(v: str | None, default: bool) -> bool:
    return default if v is None else v.strip().lower() in {"1", "true", "yes", "on"}


@dataclass
class CameraSettings:
    source: str = "esp32"
    ip: str = ""
    stream_url: str = ""
    snapshot_url: str = ""
    status_url: str = ""          # optional JSON status endpoint (our firmware: /status)
    timeout: float = 10.0
    reconnect_interval: float = 3.0
    enabled: bool = True

    @classmethod
    def from_env(cls) -> "CameraSettings":
        return cls(
            source=os.getenv("CAMERA_SOURCE", "esp32").strip().lower(),
            ip=os.getenv("ESP32_CAM_IP", "").strip(),
            stream_url=os.getenv("ESP32_CAM_STREAM_URL", "").strip(),
            snapshot_url=os.getenv("ESP32_CAM_SNAPSHOT_URL", "").strip(),
            status_url=os.getenv("ESP32_CAM_STATUS_URL", "").strip(),
            timeout=float(os.getenv("CAMERA_TIMEOUT", "10") or 10),
            reconnect_interval=float(os.getenv("CAMERA_RECONNECT_INTERVAL", "3") or 3),
            enabled=_bool(os.getenv("CAMERA_ENABLED"), True),
        )

    def validate(self) -> list[str]:
        """Return a list of problems (empty list = configuration is usable)."""
        problems: list[str] = []
        if not self.enabled:
            return problems
        if self.source != "esp32":
            problems.append(f"Unsupported CAMERA_SOURCE '{self.source}'.")
        if not (self.stream_url or self.snapshot_url):
            problems.append("Set ESP32_CAM_STREAM_URL and/or ESP32_CAM_SNAPSHOT_URL "
                            "(endpoints depend on the firmware, so they are never guessed from the IP).")
        for label, url in (("stream", self.stream_url), ("snapshot", self.snapshot_url),
                           ("status", self.status_url)):
            if url:
                p = urlparse(url)
                if p.scheme not in {"http", "https", "rtsp"} or not p.netloc:
                    problems.append(f"Invalid {label} URL: {url!r}")
        if self.timeout <= 0:
            problems.append("CAMERA_TIMEOUT must be > 0.")
        if self.reconnect_interval <= 0:
            problems.append("CAMERA_RECONNECT_INTERVAL must be > 0.")
        return problems

    @property
    def is_configured(self) -> bool:
        return self.enabled and not self.validate()
