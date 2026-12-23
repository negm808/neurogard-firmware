"""MAX30100 FIFO reader and conservative experimental pulse estimates.

FIFO values are unsigned 16-bit IR and red words. SpO2 remains disabled unless
device-specific calibration coefficients are supplied; estimates are not medical.
"""

import time


class MAX30100:
    ADDRESS = 0x57
    PART_ID = 0x11

    REG_INT_STATUS = 0x00
    REG_INT_ENABLE = 0x01
    REG_FIFO_WRITE_PTR = 0x02
    REG_FIFO_OVERFLOW = 0x03
    REG_FIFO_READ_PTR = 0x04
    REG_FIFO_DATA = 0x05
    REG_MODE_CONFIG = 0x06
    REG_SPO2_CONFIG = 0x07
    REG_LED_CONFIG = 0x09
    REG_PART_ID = 0xFF

    FIFO_SIZE = 16
    ADC_MAX = 0xFFFF

    def __init__(self, i2c, address=ADDRESS, sample_rate_hz=100,
                 window_seconds=5, red_led_current=3, ir_led_current=3,
                 fifo_read_limit=4):
        if address != self.ADDRESS:
            raise ValueError("MAX30100 address must be 0x57")
        if sample_rate_hz not in (50, 100):
            raise ValueError("MAX30100 16-bit mode supports 50 or 100 samples/s")
        if window_seconds < 3 or fifo_read_limit < 1:
            raise ValueError("PPG window must be >=3 seconds and FIFO limit positive")
        if not (0 <= red_led_current <= 15 and 0 <= ir_led_current <= 15):
            raise ValueError("MAX30100 LED current codes must be 0..15")

        self.i2c, self.address = i2c, address
        self.sample_rate_hz = sample_rate_hz
        self.window_samples = sample_rate_hz * window_seconds
        self.fifo_read_limit = fifo_read_limit

        part = self._read(self.REG_PART_ID)
        if part != self.PART_ID:
            raise OSError("MAX30100 PART_ID mismatch: 0x%02x" % part)

        # Reset and wait briefly for RESET to self-clear before configuring.
        self._write(self.REG_MODE_CONFIG, 0x40)
        for _ in range(20):
            if not (self._read(self.REG_MODE_CONFIG) & 0x40):
                break
            self._sleep_ms(5)
        else:
            raise OSError("MAX30100 reset did not complete")

        # 16-bit ADC (1.6 ms pulse), 100/50 sps, dual red+IR SpO2 mode.
        rate_code = 0x01 if sample_rate_hz == 100 else 0x00
        self._write(self.REG_MODE_CONFIG, 0x00)  # Standby during setup.
        self._write(self.REG_INT_ENABLE, 0x00)  # Poll FIFO; no INT pin required.
        self._write(self.REG_SPO2_CONFIG, 0x40 | (rate_code << 2) | 0x03)
        self._write(self.REG_LED_CONFIG, (red_led_current << 4) | ir_led_current)
        self._reset_fifo()
        self._write(self.REG_MODE_CONFIG, 0x03)  # SpO2 mode: red + IR.

        self.samples = []
        self.samples_received = 0
        self.fifo_overflows = 0
        self._last_processed_count = -1
        self.last_estimate = {"heart_rate_bpm": None, "spo2_percent": None,
                              "signal_quality": "insufficient_samples"}

    @staticmethod
    def _sleep_ms(milliseconds):
        if hasattr(time, "sleep_ms"):
            time.sleep_ms(milliseconds)
        else:
            time.sleep(milliseconds / 1000.0)

    def _read(self, register):
        raw = self.i2c.readfrom_mem(self.address, register, 1)
        if len(raw) != 1:
            raise OSError("Incomplete MAX30100 register read")
        return raw[0]

    def _write(self, register, value):
        self.i2c.writeto_mem(self.address, register, bytes((value,)))

    def _reset_fifo(self):
        self._write(self.REG_FIFO_WRITE_PTR, 0)
        self._write(self.REG_FIFO_OVERFLOW, 0)
        self._write(self.REG_FIFO_READ_PTR, 0)

    @staticmethod
    def _word(high, low):
        return (high << 8) | low

    def read_samples(self, limit=None):
        """Return up to `limit` available samples without waiting for new data."""
        if limit is None:
            limit = self.fifo_read_limit
        if not isinstance(limit, int) or limit < 0:
            raise ValueError("FIFO read limit must be a non-negative integer")

        overflow = self._read(self.REG_FIFO_OVERFLOW) & 0x0F
        if overflow:
            # Datasheet recommends pointer initialization when starting a new
            # conversion; briefly stop conversions before resetting the FIFO.
            self._write(self.REG_MODE_CONFIG, 0x00)
            self._reset_fifo()
            self._write(self.REG_MODE_CONFIG, 0x03)
            self.fifo_overflows += overflow
            self.samples = []
            self.last_estimate = {"heart_rate_bpm": None, "spo2_percent": None,
                                  "signal_quality": "fifo_overflow"}
            self._last_processed_count = self.samples_received
            return []

        write_ptr = self._read(self.REG_FIFO_WRITE_PTR) & 0x0F
        read_ptr = self._read(self.REG_FIFO_READ_PTR) & 0x0F
        available = (write_ptr - read_ptr) & 0x0F
        count = min(available, limit)
        fresh = []
        for _ in range(count):
            # MAX30100 FIFO_DATA is a special non-incrementing register: each
            # byte read advances through IR_MSB, IR_LSB, RED_MSB, RED_LSB.
            raw = self.i2c.readfrom_mem(self.address, self.REG_FIFO_DATA, 4)
            if len(raw) != 4:
                raise OSError("Incomplete MAX30100 FIFO sample")
            ir = self._word(raw[0], raw[1])
            red = self._word(raw[2], raw[3])
            sample = {"red": red, "ir": ir}
            fresh.append(sample)
            self.samples.append(sample)

        self.samples_received += len(fresh)
        if len(self.samples) > self.window_samples:
            self.samples = self.samples[-self.window_samples:]
        return fresh

    @staticmethod
    def _mean(values):
        return sum(values) / len(values)

    def estimate(self, calibration_a=None, calibration_b=None):
        samples = self.samples
        if len(samples) < self.sample_rate_hz * 3:
            self.last_estimate = {"heart_rate_bpm": None, "spo2_percent": None,
                                  "signal_quality": "insufficient_samples"}
            self._last_processed_count = self.samples_received
            return dict(self.last_estimate)

        self._last_processed_count = self.samples_received
        for sample in samples:
            try:
                red, ir = sample["red"], sample["ir"]
                if (not isinstance(red, int) or not isinstance(ir, int)
                        or red < 0 or ir < 0 or red > self.ADC_MAX or ir > self.ADC_MAX):
                    raise ValueError("invalid ADC sample")
            except (KeyError, TypeError, ValueError):
                self.last_estimate = {"heart_rate_bpm": None, "spo2_percent": None,
                                      "signal_quality": "invalid_samples"}
                return dict(self.last_estimate)

        ir = [sample["ir"] for sample in samples]
        red = [sample["red"] for sample in samples]
        ir_dc, red_dc = self._mean(ir), self._mean(red)
        if ir_dc <= 0 or red_dc <= 0:
            quality = "poor_contact"
        elif max(ir) >= 0xFF00 or max(red) >= 0xFF00:
            quality = "saturated"
        else:
            quality = "ok"
        if quality != "ok":
            self.last_estimate = {"heart_rate_bpm": None, "spo2_percent": None,
                                  "signal_quality": quality}
            return dict(self.last_estimate)

        centered = [value - ir_dc for value in ir]
        ac_rms = (sum(value * value for value in centered) / len(centered)) ** 0.5
        perfusion = ac_rms / ir_dc
        if perfusion < 0.001 or perfusion > 0.20:
            self.last_estimate = {"heart_rate_bpm": None, "spo2_percent": None,
                                  "signal_quality": "weak_or_unstable_pulse"}
            return dict(self.last_estimate)

        threshold = ac_rms * 0.45
        peaks = []
        refractory = int(self.sample_rate_hz * 0.30)
        last_peak = -refractory
        for index in range(1, len(centered) - 1):
            if (centered[index] > threshold and centered[index] >= centered[index - 1]
                    and centered[index] > centered[index + 1]
                    and index - last_peak >= refractory):
                peaks.append(index)
                last_peak = index
        if len(peaks) < 3:
            quality, hr = "no_stable_pulse", None
        else:
            intervals = [peaks[i] - peaks[i - 1] for i in range(1, len(peaks))]
            average = self._mean(intervals)
            variability = (max(intervals) - min(intervals)) / average
            hr = 60.0 * self.sample_rate_hz / average
            if hr < 40 or hr > 180 or variability > 0.35:
                quality, hr = "irregular_or_implausible_pulse", None

        spo2 = None
        if hr is not None and calibration_a is not None and calibration_b is not None:
            red_centered = [value - red_dc for value in red]
            red_ac = (sum(value * value for value in red_centered) / len(red_centered)) ** 0.5
            ratio = (red_ac / red_dc) / perfusion
            value = float(calibration_a) - float(calibration_b) * ratio
            if 70 <= value <= 100:
                spo2 = value
            else:
                quality = "spo2_out_of_range"
        elif hr is not None:
            quality = "pulse_valid_spo2_uncalibrated"
        self.last_estimate = {"heart_rate_bpm": hr, "spo2_percent": spo2,
                              "signal_quality": quality}
        return dict(self.last_estimate)

    def status(self, fresh_samples=None, calibration_a=None, calibration_b=None):
        # Keep the existing 250 ms processing cadence while FIFO reads remain
        # bounded and non-blocking in the firmware's 40 ms sampling loop.
        if (self._last_processed_count < 0 or
                self.samples_received - self._last_processed_count >= max(1, self.sample_rate_hz // 4)):
            estimate = self.estimate(calibration_a, calibration_b)
        else:
            estimate = self.last_estimate
        result = {"connected": True, "signal_quality": estimate["signal_quality"],
                  "heart_rate_bpm": estimate["heart_rate_bpm"],
                  "spo2_percent": estimate["spo2_percent"],
                  "fifo_overflows": self.fifo_overflows}
        if self.samples:
            result.update({"raw_red": self.samples[-1]["red"], "raw_ir": self.samples[-1]["ir"]})
        return result
