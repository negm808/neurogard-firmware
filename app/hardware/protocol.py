"""Wire protocol shared by the host and the Pico W firmware (firmware/pico_w/main.py, usb_link.py, speaker.py).

USB serial (Pico -> host): one JSON object per line, e.g.
    {"type": "gps", "fix": true, "lat": 30.0444, "lon": 31.2357, "sats": 7, "utc": "12:30:05", ...}
    {"type": "status", "fw": "1.0", "wifi": true, "ip": "192.168.1.40", "wiring_verified": false}
    {"type": "log", "msg": "..."}
Non-JSON lines (MicroPython REPL banner, tracebacks) are ignored by the host.
USB serial (host -> Pico): {"cmd": "status"} | {"cmd": "ping"}

Wi-Fi TCP audio (host -> Pico, port PICO_AUDIO_PORT):
    header = b"KTA1" + <uint32 sample_rate> + <uint16 bits=16> + <uint16 channels=1> + <uint32 n_bytes>
    followed by n_bytes of little-endian signed 16-bit mono PCM.
    Pico answers b"OK\\n" after playback or b"ERR <reason>\\n".
"""
from __future__ import annotations

import json
import struct

AUDIO_MAGIC = b"KTA1"
HEADER_FMT = "<4sIHHI"
HEADER_SIZE = struct.calcsize(HEADER_FMT)


def pack_audio_header(sample_rate: int, n_bytes: int, bits: int = 16, channels: int = 1) -> bytes:
    return struct.pack(HEADER_FMT, AUDIO_MAGIC, sample_rate, bits, channels, n_bytes)


def unpack_audio_header(data: bytes) -> tuple[int, int, int, int]:
    magic, rate, bits, ch, n = struct.unpack(HEADER_FMT, data[:HEADER_SIZE])
    if magic != AUDIO_MAGIC:
        raise ValueError("bad magic")
    return rate, bits, ch, n


def parse_line(line: bytes | str) -> dict | None:
    """Return the JSON message or None for noise / corrupt lines."""
    if isinstance(line, bytes):
        line = line.decode("utf-8", errors="replace")
    line = line.strip()
    if not line.startswith("{"):
        return None
    try:
        msg = json.loads(line)
    except ValueError:
        return None
    return msg if isinstance(msg, dict) and "type" in msg else None


def command(cmd: str) -> bytes:
    return (json.dumps({"cmd": cmd}) + "\n").encode()
