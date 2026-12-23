import sys
import types
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from gps_manager import GPSManager, _coordinate, parse_nmea


def sentence(body):
    checksum = 0
    for char in body:
        checksum ^= ord(char)
    return "$%s*%02X\r\n" % (body, checksum)


def test_realistic_rmc_and_gga_coordinates_metadata():
    rmc = parse_nmea("$GPRMC,123519,A,4807.038,N,01131.000,E,022.4,084.4,230394,003.1,W*6A")
    assert rmc["fix_valid"] is True
    assert rmc["latitude"] == pytest.approx(48.1173)
    assert rmc["longitude"] == pytest.approx(11.5166667)
    gga = parse_nmea("$GPGGA,123519,4807.038,N,01131.000,E,1,08,0.9,545.4,M,46.9,M,,*47")
    assert gga["fix_valid"] is True
    assert gga["satellites"] == 8
    assert gga["hdop"] == pytest.approx(0.9)


def test_checksum_required_and_invalid_checksum_rejected():
    body = "GPRMC,123519,A,4807.038,N,01131.000,E,0,0,230394,,"
    good = sentence(body).strip()
    assert parse_nmea(good) is not None
    assert parse_nmea(good[:-2] + "00") is None
    assert parse_nmea("$" + body) is None


def test_no_fix_and_missing_fields_never_return_coordinates():
    no_fix = parse_nmea(sentence("GPGGA,123519,,,,,0,00,99.99,,,,,,").strip())
    assert no_fix["fix_valid"] is False
    assert no_fix["latitude"] is None and no_fix["longitude"] is None
    missing = parse_nmea(sentence("GPRMC,123519,A,,,,,0,0,230394,,").strip())
    assert missing["fix_valid"] is False
    assert parse_nmea(sentence("GPGGA,123519,9999.000,N,18100.000,E,1,08,0.9,,,,,,").strip())["fix_valid"] is False
    assert _coordinate("4860.000", "N") is None
    assert _coordinate("48nan", "N") is None
    assert parse_nmea(sentence("GPGGA,123519,4807.038,N,01131.000,E,1,101,0.9,,,,,,").strip()) is None


def test_uart1_pin_config_and_multiple_sentence_buffer(monkeypatch):
    import config
    import gps_manager

    assert (config.GPS_UART_ID, config.GPS_TX_PIN, config.GPS_RX_PIN, config.GPS_BAUDRATE) == (1, 8, 9, 9600)

    class Pin:
        def __init__(self, pin):
            self.pin = pin

    class UART:
        def __init__(self, uart_id, **kwargs):
            assert uart_id == 1 and kwargs["baudrate"] == 9600
            assert kwargs["tx"].pin == 8 and kwargs["rx"].pin == 9
            self.data = (sentence("GPGGA,123519,4807.038,N,01131.000,E,1,08,0.9,,,,,,") +
                         sentence("GPRMC,123520,A,4807.038,N,01131.000,E,0,0,230394,,")).encode()

        def any(self):
            return len(self.data)

        def read(self, count):
            result, self.data = self.data[:count], self.data[count:]
            return result

    monkeypatch.setitem(sys.modules, "machine", types.SimpleNamespace(UART=UART, Pin=Pin))
    ticks = [1000]
    monkeypatch.setattr(gps_manager.time, "ticks_ms", lambda: ticks[0], raising=False)
    monkeypatch.setattr(gps_manager.time, "ticks_diff", lambda a, b: a - b, raising=False)
    gps = GPSManager()
    reading = gps.read()
    assert reading["fix_valid"] is True
    assert reading["satellites"] == 8 and reading["hdop"] == pytest.approx(0.9)
    assert gps.buffer == b""


def test_stale_fix_is_cleared(monkeypatch):
    import gps_manager
    now = [1000]
    monkeypatch.setattr(gps_manager.time, "ticks_ms", lambda: now[0], raising=False)
    monkeypatch.setattr(gps_manager.time, "ticks_diff", lambda a, b: a - b, raising=False)
    gps = GPSManager.__new__(GPSManager)
    gps.uart = types.SimpleNamespace(any=lambda: 0)
    gps.buffer = b""
    gps.latest = {"latitude": 1.0, "longitude": 2.0, "fix_valid": True, "hdop": 1.0, "satellites": 5}
    gps.latest_at_ms = 1000
    now[0] = 12001
    reading = gps.read()
    assert reading["fix_valid"] is False and reading["latitude"] is None


def test_gps_input_states_distinguish_silence_partial_and_no_fix(monkeypatch):
    import gps_manager

    monkeypatch.setattr(gps_manager.time, "ticks_ms", lambda: 1000, raising=False)
    monkeypatch.setattr(gps_manager.time, "ticks_diff", lambda a, b: a - b, raising=False)

    class UART:
        def __init__(self, data=b""):
            self.data = data
        def any(self):
            return len(self.data)
        def read(self, count):
            result, self.data = self.data[:count], self.data[count:]
            return result

    gps = GPSManager.__new__(GPSManager)
    gps.uart, gps.buffer, gps.latest, gps.latest_at_ms = UART(), b"", None, None
    gps.uart_bytes_received, gps.last_uart_bytes_ms, gps.invalid_nmea_count = 0, None, 0
    assert gps.read()["input_state"] == "no_uart_bytes"

    gps.uart = UART(b"$GPGGA,123519,4807.038,N")
    assert gps.read()["input_state"] == "incomplete_nmea"

    gps = GPSManager.__new__(GPSManager)
    gps.uart = UART(sentence("GPGGA,123519,,,,,0,00,99.99,,,,,,").encode())
    gps.buffer, gps.latest, gps.latest_at_ms = b"", None, None
    gps.uart_bytes_received, gps.last_uart_bytes_ms, gps.invalid_nmea_count = 0, None, 0
    result = gps.read()
    assert result["input_state"] == "valid_nmea_no_fix"
    assert result["fix_valid"] is False and result["satellites"] == 0
    assert result["latitude"] is None and result["longitude"] is None


# Captured from the real NEO-6M on the Pico W board (UART1 GP8/GP9, 9600 baud),
# 2026-11-28, indoors with no satellite fix.
REAL_CAPTURE = [
    "$GPRMC,,V,,,,,,,,,,N*53",
    "$GPVTG,,,,,,,,,N*30",
    "$GPGGA,,,,,,0,00,99.99,,,,,,*48",
    "$GPGSA,A,1,,,,,,,,,,,,,99.99,99.99,99.99*30",
    "$GPGLL,,,,,,V,N*64",
]


def test_real_neo6m_capture_no_fix():
    rmc, gga = parse_nmea(REAL_CAPTURE[0]), parse_nmea(REAL_CAPTURE[2])
    assert rmc["fix_valid"] is False and rmc["latitude"] is None
    assert gga["fix_valid"] is False and gga["satellites"] == 0 and gga["hdop"] is None
    assert parse_nmea(REAL_CAPTURE[1]) is None and parse_nmea(REAL_CAPTURE[4]) is None
