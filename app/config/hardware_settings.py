"""Host-side settings for the Raspberry Pi Pico W link (USB serial for GPS/status,
Wi-Fi TCP for I2S speaker audio). Pin assignments live on the Pico in firmware/pico_w/config.py."""
from __future__ import annotations

import ipaddress
import os
from dataclasses import dataclass

from dotenv import load_dotenv

from config.settings import BASE_DIR

load_dotenv(BASE_DIR / ".env")


def _bool(v: str | None, default: bool) -> bool:
    return default if v is None else v.strip().lower() in {"1", "true", "yes", "on"}


def _num(name: str, default: float) -> float:
    try:
        return float(os.getenv(name, "") or default)
    except ValueError:
        return default


@dataclass
class HardwareSettings:
    pico_enabled: bool = False
    pico_serial_port: str = ""            # e.g. COM5 on Windows, /dev/ttyACM0 on Linux
    pico_baud: int = 115200               # USB CDC ignores baud, but pyserial needs a value
    pico_audio_host: str = ""             # Pico W IP on the LAN (printed by the Pico at boot)
    pico_audio_port: int = 5005
    pico_audio_rate: int = 16000          # PCM rate streamed to the MAX98357A
    pico_audio_target_dbfs: float = -16.0 # speech loudness for the Pico W speaker
    pico_timeout: float = 3.0
    pico_reconnect_interval: float = 3.0
    gps_enabled: bool = True
    gps_stale_seconds: float = 10.0

    @classmethod
    def from_env(cls) -> "HardwareSettings":
        return cls(
            pico_enabled=_bool(os.getenv("PICO_ENABLED"), False),
            pico_serial_port=os.getenv("PICO_SERIAL_PORT", "").strip(),
            pico_baud=int(_num("PICO_BAUD", 115200)),
            pico_audio_host=os.getenv("PICO_AUDIO_HOST", "").strip(),
            pico_audio_port=int(_num("PICO_AUDIO_PORT", 5005)),
            pico_audio_rate=int(_num("PICO_AUDIO_RATE", 16000)),
            pico_audio_target_dbfs=_num("PICO_AUDIO_TARGET_DBFS", -16.0),
            pico_timeout=_num("PICO_TIMEOUT", 3.0),
            pico_reconnect_interval=_num("PICO_RECONNECT_INTERVAL", 3.0),
            gps_enabled=_bool(os.getenv("GPS_ENABLED"), True),
            gps_stale_seconds=_num("GPS_STALE_SECONDS", 10.0),
        )

    def validate(self) -> list[str]:
        p: list[str] = []
        if not self.pico_enabled:
            return p
        if not self.pico_serial_port:
            p.append("Set PICO_SERIAL_PORT (e.g. COM5). Find it in Device Manager → Ports.")
        if self.pico_baud <= 0:
            p.append("PICO_BAUD must be > 0.")
        if self.pico_audio_host:
            try:
                ipaddress.ip_address(self.pico_audio_host)
            except ValueError:
                p.append(f"PICO_AUDIO_HOST must be an IP address, got {self.pico_audio_host!r}.")
        if not 1 <= self.pico_audio_port <= 65535:
            p.append("PICO_AUDIO_PORT must be 1-65535.")
        if self.pico_audio_rate not in (8000, 16000, 22050, 24000):
            p.append("PICO_AUDIO_RATE must be 8000, 16000, 22050 or 24000.")
        if not -30.0 <= self.pico_audio_target_dbfs <= -6.0:
            p.append("PICO_AUDIO_TARGET_DBFS must be between -30 and -6 (dBFS RMS).")
        if self.pico_timeout <= 0 or self.pico_reconnect_interval <= 0:
            p.append("PICO_TIMEOUT and PICO_RECONNECT_INTERVAL must be > 0.")
        return p

    @property
    def serial_configured(self) -> bool:
        return self.pico_enabled and bool(self.pico_serial_port) and not self.validate()

    @property
    def audio_configured(self) -> bool:
        return self.pico_enabled and bool(self.pico_audio_host) and not self.validate()
