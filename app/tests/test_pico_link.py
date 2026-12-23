"""Host side of the Pico W link. Uses pyserial's loop:// (a byte loopback inside pyserial),
which exercises parsing and reconnect logic only — it is NOT a hardware test."""
import json
import socket
import threading

import serial

from config.hardware_settings import HardwareSettings
from hardware.pico_audio import PicoAudioClient
from hardware.pico_link import PicoLink
from hardware.protocol import HEADER_SIZE, pack_audio_header, parse_line, unpack_audio_header


def cfg(**kw):
    base = dict(pico_enabled=True, pico_serial_port="loop://", pico_timeout=0.2,
                pico_reconnect_interval=0.1)
    base.update(kw)
    return HardwareSettings(**base)


def test_parse_line_ignores_noise():
    assert parse_line(b"MicroPython v1.24 on 2024") is None
    assert parse_line(b"{broken json") is None
    assert parse_line(b'{"no_type": 1}') is None
    assert parse_line(b'{"type": "gps", "fix": false}')["type"] == "gps"


def test_gps_message_and_staleness():
    t = [100.0]
    link = PicoLink(cfg(gps_stale_seconds=10), clock=lambda: t[0])
    link.handle_line(json.dumps({"type": "gps", "fix": True, "lat": 30.04, "lon": 31.23, "sats": 6}))
    g = link.latest_gps()
    assert g.fix and g.lat == 30.04 and g.sats == 6
    t[0] = 111
    assert link.latest_gps() is None


def test_status_message():
    link = PicoLink(cfg())
    link.handle_line('{"type": "status", "wifi": true, "ip": "192.168.1.40"}')
    assert link.last_status["ip"] == "192.168.1.40"


def test_reader_thread_over_loopback():
    port = serial.serial_for_url("loop://", timeout=0.2)
    link = PicoLink(cfg(), serial_factory=lambda: port)
    link.start()
    port.write(b'garbage\n{"type": "gps", "fix": false, "sats": 0}\n')
    for _ in range(50):
        if link.messages_received:
            break
        threading.Event().wait(0.05)
    link.stop()
    assert link.messages_received == 1 and link.latest_gps() is not None


def test_disconnect_then_reconnect():
    calls = []

    def factory():
        calls.append(1)
        if len(calls) == 1:
            raise serial.SerialException("could not open port COM9")
        return serial.serial_for_url("loop://", timeout=0.2)

    link = PicoLink(cfg(), serial_factory=factory)
    link.start()
    for _ in range(50):
        if link.connected:
            break
        threading.Event().wait(0.05)
    link.stop()
    assert len(calls) >= 2


def test_not_configured_does_not_start():
    link = PicoLink(HardwareSettings(pico_enabled=False))
    link.start()
    assert link.status() == "disabled" and link._thread is None


def test_audio_header_roundtrip():
    h = pack_audio_header(16000, 3200)
    assert len(h) == HEADER_SIZE == 16 and unpack_audio_header(h) == (16000, 16, 1, 3200)


def test_audio_client_protocol_against_local_listener(tmp_path):
    """A local TCP listener checks the bytes the client sends (protocol test, no speaker)."""
    import numpy as np
    from audio.audio_io import write_wav
    srv = socket.socket()
    srv.bind(("127.0.0.1", 0))
    srv.listen(1)
    got = {}

    def serve():
        c, _ = srv.accept()
        hdr = c.recv(16, socket.MSG_WAITALL)
        rate, bits, ch, n = unpack_audio_header(hdr)
        data = b""
        while len(data) < n:
            data += c.recv(65536)
        got.update(rate=rate, n=n, len=len(data))
        c.sendall(b"OK\n")
        c.close()

    th = threading.Thread(target=serve)
    th.start()
    wav = write_wav(tmp_path / "a.wav", 0.2 * np.ones(24000, np.float32), 24000)
    client = PicoAudioClient(cfg(pico_audio_host="127.0.0.1", pico_audio_port=srv.getsockname()[1]))
    ok, msg = client.play_wav(wav)
    th.join(5)
    srv.close()
    assert ok, msg
    pad = int(0.15 * 16000) + int(0.30 * 16000)                         # pre-roll + tail silence
    assert got["rate"] == 16000 and got["n"] == got["len"] == 2 * (16000 + pad)   # 24k -> 16k


def test_audio_client_unreachable():
    ok, msg = PicoAudioClient(cfg(pico_audio_host="127.0.0.1", pico_audio_port=9)).play_pcm(
        __import__("numpy").zeros(100, "float32"))
    assert not ok and "not reachable" in msg


# Lines captured from the real Pico W running the merged team firmware (2026-11-28),
# including its plain-text log lines, which the host must ignore.
REAL_PICO_OUTPUT = [
    "I2C devices detected: ['0x68', '0x57']",
    "Sensor status: {'mpu6050': 'connected', 'max30100': 'connected'}",
    '{"fw": "bracelet+voice-1.0", "type": "status", "ip": null, "sensors": {"mpu6050": "connected", '
    '"max30100": "connected"}, "wifi": false, "audio": false}',
    '{"lat": null, "type": "gps", "fix": false, "hdop": null, "lon": null, "sats": 0}',
]


def test_host_parses_real_merged_firmware_output():
    link = PicoLink(cfg())
    for line in REAL_PICO_OUTPUT:
        link.handle_line(line.encode())
    assert link.messages_received == 2
    assert link.last_status["sensors"]["mpu6050"] == "connected" and link.last_status["audio"] is False
    g = link.latest_gps()
    assert g is not None and g.fix is False and g.lat is None and g.sats == 0


def test_loudness_raises_quiet_speech_without_clipping():
    import numpy as np
    from hardware.pico_audio import loudness_for_speaker
    t = np.arange(16000) / 16000
    quiet = (0.1 * np.sin(2 * np.pi * 220 * t)).astype(np.float32)          # ~ -23 dBFS RMS
    loud = loudness_for_speaker(quiet, target_dbfs=-16.0)
    rms_db = 20 * np.log10(np.sqrt(np.mean(loud ** 2)))
    assert -17.0 < rms_db < -15.0 and np.abs(loud).max() <= 1.0
    hot = loudness_for_speaker((0.9 * np.sin(2 * np.pi * 220 * t)).astype(np.float32), target_dbfs=-8.0)
    assert np.abs(hot).max() <= 1.0                                       # soft limiter, no clipping
    assert np.all(loudness_for_speaker(np.zeros(100, np.float32)) == 0)   # silence untouched
