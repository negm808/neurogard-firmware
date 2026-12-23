"""NEO-6M NMEA reader: parses valid RMC/GGA sentences without external packages."""

from config import GPS_BAUDRATE, GPS_RX_PIN, GPS_STALE_AFTER_MS, GPS_TX_PIN, GPS_UART_ID
import time


def _coordinate(value, hemisphere):
    if not value or hemisphere not in ("N", "S", "E", "W"):
        return None
    dot = value.find(".")
    degree_digits = (dot if dot >= 0 else len(value)) - 2
    if degree_digits < 1:
        return None
    try:
        degrees = float(value[:degree_digits])
        minutes = float(value[degree_digits:])
    except ValueError:
        return None
    if (minutes != minutes or degrees != degrees or abs(minutes) == float("inf") or
            abs(degrees) == float("inf") or minutes < 0 or minutes >= 60 or degrees < 0):
        return None
    limit = 90 if hemisphere in ("N", "S") else 180
    if degrees > limit or (degrees == limit and minutes != 0):
        return None
    result = degrees + minutes / 60.0
    return -result if hemisphere in ("S", "W") else result


def parse_nmea(line):
    if isinstance(line, bytes):
        line = line.decode("ascii", "ignore")
    line = line.strip()
    if not line.startswith("$"):
        return None
    if "*" not in line:
        return None
    if "*" in line:
        body, checksum = line[1:].split("*", 1)
        if len(checksum) != 2:
            return None
        value = 0
        for char in body:
            value ^= ord(char)
        try:
            if value != int(checksum[:2], 16):
                return None
        except ValueError:
            return None
    else:
        body = line[1:]
    fields = body.split(",")
    kind = fields[0][-3:]
    try:
        if kind == "RMC" and len(fields) > 6:
            valid = fields[2] == "A"
            latitude = _coordinate(fields[3], fields[4]) if valid else None
            longitude = _coordinate(fields[5], fields[6]) if valid else None
            valid = bool(valid and latitude is not None and longitude is not None)
            return {"latitude": latitude if valid else None, "longitude": longitude if valid else None,
                    "fix_valid": valid, "satellites": None, "hdop": None}
        if kind == "GGA" and len(fields) > 7:
            quality, satellites = int(fields[6] or "0"), int(fields[7] or "0")
            latitude = _coordinate(fields[2], fields[3]) if quality > 0 else None
            longitude = _coordinate(fields[4], fields[5]) if quality > 0 else None
            hdop = float(fields[8]) if len(fields) > 8 and fields[8] else None
            if satellites < 0 or satellites > 100:
                return None
            if hdop is not None and (hdop != hdop or abs(hdop) == float("inf") or hdop < 0):
                return None
            # 99.99 is the receiver's conventional sentinel for unavailable DOP.
            if hdop is not None and hdop > 99:
                hdop = None
            valid = bool(quality > 0 and latitude is not None and longitude is not None)
            return {"latitude": latitude if valid else None, "longitude": longitude if valid else None,
                    "fix_valid": valid, "satellites": satellites, "hdop": hdop}
    except (ValueError, IndexError):
        return None
    return None


class GPSManager:
    def __init__(self):
        from machine import UART, Pin
        self.uart = UART(GPS_UART_ID, baudrate=GPS_BAUDRATE, tx=Pin(GPS_TX_PIN), rx=Pin(GPS_RX_PIN))
        self.latest = None
        self.latest_at_ms = None
        self.buffer = b""
        self.uart_bytes_received = 0
        self.last_uart_bytes_ms = None
        self.invalid_nmea_count = 0

    def read(self):
        waiting = self.uart.any()
        if waiting:
            data = self.uart.read(waiting)
            if data:
                self.buffer += data
                self.uart_bytes_received += len(data)
                self.last_uart_bytes_ms = time.ticks_ms()
        while b"\n" in self.buffer:
            line, self.buffer = self.buffer.split(b"\n", 1)
            result = parse_nmea(line)
            if result:
                # RMC and GGA describe different fields. Merge only metadata from
                # the latest valid GGA, and never let an invalid sentence erase it.
                if result.get("fix_valid") and result.get("hdop") is None and self.latest:
                    if self.latest.get("hdop") is not None:
                        result["hdop"] = self.latest["hdop"]
                    if self.latest.get("satellites") is not None:
                        result["satellites"] = self.latest["satellites"]
                self.latest = result
                self.latest_at_ms = time.ticks_ms()
            else:
                self.invalid_nmea_count += 1
        # Preserve a partial final sentence but bound it if a corrupt stream
        # never supplies a newline. Complete sentences above are not discarded.
        if len(self.buffer) > 512:
            self.buffer = self.buffer[-512:]
        now_ms = time.ticks_ms()
        last_uart_bytes_ms = getattr(self, "last_uart_bytes_ms", None)
        uart_age_ms = (None if last_uart_bytes_ms is None else
                       time.ticks_diff(now_ms, last_uart_bytes_ms))
        if self.latest is None:
            if self.uart_bytes_received == 0:
                state = "no_uart_bytes"
            elif self.buffer:
                state = "incomplete_nmea"
            else:
                state = "unparsed_nmea"
            return {"latitude": None, "longitude": None, "fix_valid": False,
                    "age_ms": None, "uart_age_ms": uart_age_ms,
                    "input_state": state, "satellites": None}
        result = dict(self.latest)
        age_ms = (None if self.latest_at_ms is None else
                  time.ticks_diff(now_ms, self.latest_at_ms))
        result["age_ms"] = age_ms
        if age_ms is None or age_ms > GPS_STALE_AFTER_MS:
            result["fix_valid"] = False
            result["latitude"] = None
            result["longitude"] = None
            state = "stale_nmea"
        elif self.buffer:
            state = "incomplete_nmea"
        elif result.get("fix_valid"):
            state = "gps_fix"
        else:
            state = "valid_nmea_no_fix"
        result["input_state"] = state
        result["uart_age_ms"] = uart_age_ms
        return result
