"""JSON-lines over USB serial for the laptop voice assistant (app/ in this folder).

The laptop reads these lines with pyserial (app/hardware/pico_link.py). One JSON object
per line; any other printed text (logs) is ignored by the reader. Protocol:
    {"type": "gps", "fix": bool, "lat": float|null, "lon": float|null, "sats": int|null, "hdop": float|null}
    {"type": "status", "fw": "...", "wifi": bool, "ip": str|null, "audio": bool, "sensors": {...}}
This only prints; it never blocks and needs no Wi-Fi.
"""

import json

FW_VERSION = "pico+voice-1.0"   # devices flashed before 2026-11-29 report "bracelet+voice-1.0"


def _emit(obj):
    try:
        print(json.dumps(obj))
    except Exception:
        pass


def gps_message(gps_data):
    """Map this firmware's GPS dict (gps_manager.GPSManager.read) to the USB protocol."""
    gps_data = gps_data or {}
    fix = bool(gps_data.get("fix_valid"))
    return {"type": "gps", "fix": fix,
            "lat": gps_data.get("latitude") if fix else None,
            "lon": gps_data.get("longitude") if fix else None,
            "sats": gps_data.get("satellites"), "hdop": gps_data.get("hdop")}


def status_message(wifi_connected, ip=None, audio_ready=False, sensors=None, extra=None):
    msg = {"type": "status", "fw": FW_VERSION, "wifi": bool(wifi_connected), "ip": ip,
           "audio": bool(audio_ready), "sensors": dict(sensors or {})}
    try:
        import gc
        msg["mem_free"] = gc.mem_free()
    except (ImportError, AttributeError):
        pass
    msg.update(extra or {})
    return msg


def emit_gps(gps_data):
    _emit(gps_message(gps_data))


def emit_status(wifi_connected, ip=None, audio_ready=False, sensors=None, extra=None):
    _emit(status_message(wifi_connected, ip, audio_ready, sensors, extra))
