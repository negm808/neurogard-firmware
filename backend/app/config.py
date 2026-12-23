from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]


def _load_root_dotenv():
    """Load non-empty root .env values without replacing process-level settings."""
    env_path = ROOT / ".env"
    if not env_path.is_file():
        return
    try:
        lines = env_path.read_text(encoding="utf-8").splitlines()
    except OSError:
        return
    for line in lines:
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        name, value = line.split("=", 1)
        name, value = name.strip(), value.strip().strip('"').strip("'")
        if name and value and name not in os.environ:
            os.environ[name] = value


@dataclass(frozen=True)
class Settings:
    database_path: Path = ROOT / "data" / "bracelet.sqlite3"
    device_token: str = ""
    admin_token: str = ""
    face_service_url: str = "http://127.0.0.1:8101"
    voice_service_url: str = "http://127.0.0.1:8102"
    request_timeout_seconds: float = 8.0
    max_camera_image_bytes: int = 8 * 1024 * 1024
    geofence_debounce_count: int = 2
    alert_dedupe_seconds: int = 60
    gps_max_age_seconds: int = 120
    gps_max_hdop: float = 5.0

    @classmethod
    def from_env(cls) -> "Settings":
        _load_root_dotenv()
        defaults = cls()
        return cls(
            # A relative path (e.g. "data/bracelet.sqlite3" in .env) is resolved against the project
            # root, not the current working directory — otherwise each launch folder got its own DB.
            database_path=(lambda p: p if p.is_absolute() else ROOT / p)(
                Path(os.getenv("BRACELET_DATABASE_PATH", str(defaults.database_path)))),
            device_token=os.getenv("BRACELET_DEVICE_TOKEN", ""),
            admin_token=os.getenv("BRACELET_ADMIN_TOKEN", ""),
            face_service_url=os.getenv("FACE_SERVICE_URL", defaults.face_service_url).rstrip("/"),
            voice_service_url=os.getenv("VOICE_SERVICE_URL", defaults.voice_service_url).rstrip("/"),
            request_timeout_seconds=float(os.getenv("BRACELET_REQUEST_TIMEOUT_SECONDS", defaults.request_timeout_seconds)),
            max_camera_image_bytes=int(os.getenv("BRACELET_MAX_CAMERA_IMAGE_BYTES", defaults.max_camera_image_bytes)),
            geofence_debounce_count=int(os.getenv("GEOFENCE_DEBOUNCE_COUNT", defaults.geofence_debounce_count)),
            alert_dedupe_seconds=int(os.getenv("ALERT_DEDUPE_SECONDS", defaults.alert_dedupe_seconds)),
            gps_max_age_seconds=int(os.getenv("GPS_MAX_AGE_SECONDS", defaults.gps_max_age_seconds)),
            gps_max_hdop=float(os.getenv("GPS_MAX_HDOP", defaults.gps_max_hdop)),
        )
