"""I2S speaker output (MAX98357A-type amplifier) fed by the laptop over Wi-Fi TCP.

IMPLEMENTED – NOT HARDWARE VALIDATED. Disabled unless config.AUDIO_ENABLED is True and
all three I2S pins are set to the REAL wiring (the amp's pins are not documented yet).

Protocol (matches app/hardware/protocol.py on the laptop):
    header = b"KTA1" + <uint32 rate> + <uint16 bits=16> + <uint16 channels=1> + <uint32 n_bytes>
    then n_bytes of little-endian signed 16-bit mono PCM; reply b"OK\\n" or b"ERR <reason>\\n".
"""

import struct

MAGIC = b"KTA1"
HEADER_SIZE = 16


def parse_header(data):
    """Return (rate, n_bytes) or raise ValueError. Pure function (tested on the host)."""
    if len(data) < HEADER_SIZE:
        raise ValueError("short header")
    magic, rate, bits, channels, n_bytes = struct.unpack("<4sIHHI", data[:HEADER_SIZE])
    if magic != MAGIC:
        raise ValueError("bad magic")
    if bits != 16 or channels != 1:
        raise ValueError("only 16-bit mono")
    if not 8000 <= rate <= 24000:
        raise ValueError("rate out of range")
    if n_bytes % 2:
        raise ValueError("odd byte count")
    return rate, n_bytes


def pins_configured(config):
    sck = getattr(config, "I2S_SCK_PIN", None)
    ws = getattr(config, "I2S_WS_PIN", None)
    sd = getattr(config, "I2S_SD_PIN", None)
    if None in (sck, ws, sd):
        return False
    reserved = {getattr(config, "I2C_SDA_PIN", 4), getattr(config, "I2C_SCL_PIN", 5),
                getattr(config, "GPS_TX_PIN", 8), getattr(config, "GPS_RX_PIN", 9),
                getattr(config, "MAX30100_INT_PIN", 6), getattr(config, "MIC_SD_PIN", 20)}
    if {sck, ws, sd} & reserved:
        raise ValueError("I2S pins collide with I2C, GPS, sensor INT or mic pins")
    if ws != sck + 1:
        raise ValueError("RP2040 I2S needs WS (LRC) pin = SCK (BCLK) pin + 1")
    return True


class Speaker:
    def __init__(self, config):
        self.config = config
        self._i2s = None
        self._rate = None
        self.busy = False
        self.ready = False
        self.last_error = None
        # The team firmware leaves little free RAM, so every buffer is allocated ONCE
        # here (before the heap fragments) and reused for every playback.
        self._chunk = bytearray(1024)
        self._silence = bytes(512)
        self._writer = None
        self.ibuf = 0

    def _open(self, rate):
        import gc
        import uasyncio as asyncio
        from machine import I2S, Pin
        if self._i2s is not None and self._rate == rate:
            return
        self.close()
        gc.collect()
        c = self.config
        # The I2S buffer is the jitter buffer for Wi-Fi: 16 kHz mono = 32000 bytes/s, so
        # 32000 bytes rides out a 1 s hiccup. Try the configured size, then smaller ones.
        wanted = getattr(c, "I2S_BUFFER_BYTES", 32000)
        for size in (wanted, 24000, 16000, 8000):
            if size > wanted:
                continue
            try:
                self._i2s = I2S(getattr(c, "I2S_ID", 0), sck=Pin(c.I2S_SCK_PIN), ws=Pin(c.I2S_WS_PIN),
                                sd=Pin(c.I2S_SD_PIN), mode=I2S.TX, bits=16, format=I2S.MONO,
                                rate=rate, ibuf=size)
                self.ibuf = size
                break
            except MemoryError:
                gc.collect()
        else:
            raise MemoryError("no RAM for any I2S buffer size")
        self._writer = asyncio.StreamWriter(self._i2s)
        self._rate = rate

    def close(self):
        if self._i2s is not None:
            try:
                self._i2s.deinit()
            except Exception:
                pass
        self._i2s = None
        self._writer = None
        self._rate = None

    async def _play(self, reader, n_bytes, rate):
        from machine import I2S
        shift = getattr(self.config, "AUDIO_VOLUME_SHIFT", 0)
        self._open(rate)
        writer = self._writer
        mv = memoryview(self._chunk)
        size = len(self._chunk)
        remaining = n_bytes
        while remaining > 0:
            want = min(size, remaining)
            got = 0
            while got < want:                     # fill the fixed buffer, no new allocations
                n = await reader.readinto(mv[got:want])
                if not n:
                    raise OSError("stream ended early")
                got += n
            remaining -= got
            if shift:
                I2S.shift(buf=mv[:got], bits=16, shift=-shift)
            writer.out_buf = mv[:got]
            await writer.drain()
        writer.out_buf = self._silence            # short silence so the tail is not cut off
        await writer.drain()

    async def handle_client(self, reader, writer):
        try:
            header = await reader.readexactly(HEADER_SIZE)
            try:
                rate, n_bytes = parse_header(header)
            except ValueError as exc:
                writer.write(b"ERR " + str(exc).encode() + b"\n")
            else:
                if self.busy:
                    writer.write(b"ERR busy\n")
                else:
                    self.busy = True
                    try:
                        await self._play(reader, n_bytes, rate)
                    finally:
                        self.busy = False
                    writer.write(b"OK\n")
            await writer.drain()
        except Exception as exc:
            self.last_error = type(exc).__name__
            print("Speaker error:", self.last_error)
        finally:
            writer.close()
            try:
                await writer.wait_closed()
            except Exception:
                pass

    async def serve_when_wifi_ready(self, wlan):
        """Start the TCP server once Wi-Fi is up. The communication task normally connects
        Wi-Fi, but it refuses to when backend settings (token/host) are missing; then the
        speaker connects with just the SSID/password after 20 s."""
        import uasyncio as asyncio
        waited = 0
        while not wlan.isconnected():
            await asyncio.sleep_ms(1000)
            waited += 1
            if waited == 20:
                ssid = getattr(self.config, "WIFI_SSID", "")
                if ssid:
                    print("Speaker: connecting Wi-Fi without backend settings")
                    wlan.active(True)
                    wlan.connect(ssid, getattr(self.config, "WIFI_PASSWORD", ""))
                else:
                    print("Speaker: no WIFI_SSID in device_secrets.py; waiting")
        self._open(16000)                         # reserve I2S memory early (laptop sends 16 kHz)
        port = getattr(self.config, "AUDIO_TCP_PORT", 5005)
        await asyncio.start_server(self.handle_client, "0.0.0.0", port)
        self.ready = True
        print("Speaker server on %s:%d" % (wlan.ifconfig()[0], port))
