"""USB JSON link and I2S speaker additions for the laptop voice assistant."""
import asyncio
import json
import struct
import sys
import types
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import speaker  # noqa: E402
import usb_link  # noqa: E402


def test_gps_message_maps_firmware_fields():
    msg = usb_link.gps_message({"latitude": 30.04, "longitude": 31.23, "fix_valid": True,
                                "satellites": 7, "hdop": 1.1, "device_id": "x"})
    assert msg == {"type": "gps", "fix": True, "lat": 30.04, "lon": 31.23, "sats": 7, "hdop": 1.1}


def test_gps_message_never_reports_coordinates_without_fix():
    msg = usb_link.gps_message({"latitude": 30.0, "longitude": 31.0, "fix_valid": False})
    assert msg["fix"] is False and msg["lat"] is None and msg["lon"] is None


def test_emitted_lines_are_single_json_objects(capsys):
    usb_link.emit_gps({"fix_valid": False})
    usb_link.emit_status(True, "192.168.1.5", False, {"mpu6050": "connected"})
    lines = capsys.readouterr().out.strip().splitlines()
    assert [json.loads(line)["type"] for line in lines] == ["gps", "status"]


def header(rate=16000, bits=16, ch=1, n=3200, magic=b"KTA1"):
    return struct.pack("<4sIHHI", magic, rate, bits, ch, n)


def test_parse_header_valid_and_invalid():
    assert speaker.parse_header(header()) == (16000, 3200)
    for bad in (header(magic=b"XXXX"), header(bits=8), header(ch=2), header(rate=44100),
                header(n=3), b"short"):
        with pytest.raises(ValueError):
            speaker.parse_header(bad)


def test_speaker_pins_unset_means_disabled():
    assert speaker.pins_configured(types.SimpleNamespace(I2S_SCK_PIN=None, I2S_WS_PIN=None,
                                                         I2S_SD_PIN=None)) is False


@pytest.mark.parametrize("pins", [(4, 5, 12), (10, 11, 9), (10, 12, 13)])
def test_speaker_pins_reject_conflicts_and_ws_rule(pins):
    sck, ws, sd = pins
    cfg = types.SimpleNamespace(I2S_SCK_PIN=sck, I2S_WS_PIN=ws, I2S_SD_PIN=sd)
    with pytest.raises(ValueError):
        speaker.pins_configured(cfg)


def test_speaker_pins_valid():
    assert speaker.pins_configured(types.SimpleNamespace(I2S_SCK_PIN=10, I2S_WS_PIN=11, I2S_SD_PIN=12))


def test_team_config_speaker_enabled_with_valid_pins():
    import ast
    tree = ast.parse((Path(__file__).resolve().parents[1] / "config.py").read_text(encoding="utf-8"))
    vals = {t.id: n.value for n in tree.body if isinstance(n, ast.Assign) for t in n.targets
            if isinstance(t, ast.Name)}
    assert ast.literal_eval(vals["AUDIO_ENABLED"]) is True
    cfg = types.SimpleNamespace(**{k: ast.literal_eval(v) for k, v in vals.items()
                                   if k.endswith("_PIN")})
    assert speaker.pins_configured(cfg) is True
    assert ast.literal_eval(vals["GPS_TX_PIN"]) == 8 and ast.literal_eval(vals["GPS_RX_PIN"]) == 9


def test_bad_header_reply_without_touching_hardware():
    class Reader:
        async def readexactly(self, n):
            return header(magic=b"NOPE")

    class Writer:
        def __init__(self): self.data = b""
        def write(self, b): self.data += b
        async def drain(self): pass
        def close(self): pass
        async def wait_closed(self): pass

    w = Writer()
    asyncio.run(speaker.Speaker(types.SimpleNamespace()).handle_client(Reader(), w))
    assert w.data.startswith(b"ERR bad magic")
