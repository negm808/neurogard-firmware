
"""I2C sensor lifecycle and timestamped readings."""

import time
from machine import I2C, Pin

from config import (
    I2C_FREQUENCY,
    I2C_ID,
    I2C_SCL_PIN,
    I2C_SDA_PIN,
    MAX30100_ADDRESS,
    MAX30100_FIFO_READ_LIMIT,
    MAX30100_IR_LED_CURRENT,
    MAX30100_RED_LED_CURRENT,
    MAX30100_SAMPLE_RATE_HZ,
    MAX30100_WINDOW_SECONDS,
    MPU6050_ADDRESS,
    MAX30100_SPO2_CALIBRATION_A,
    MAX30100_SPO2_CALIBRATION_B
)

from drivers.max30100 import MAX30100
from drivers.mpu6050 import MPU6050


class SensorManager:
    def __init__(self, calibration=None):
        self.i2c = I2C(
            I2C_ID,
            sda=Pin(I2C_SDA_PIN),
            scl=Pin(I2C_SCL_PIN),
            freq=I2C_FREQUENCY
        )

        self.calibration = calibration
        self.mpu = None
        self.pulse = None
        self.last_mpu_reading = None
        self.last_mpu_at_ms = None
        self.last_pulse_status = {"heart_rate_bpm": None, "spo2_percent": None,
                                  "signal_quality": "no_data"}
        self.last_pulse_at_ms = None
        self.last_vitals_at_ms = None

        self.status = {
            "mpu6050": "unavailable",
            "max30100": "unavailable"
        }

        self.last_retry_ms = 0

    def initialize(self):
        try:
            found = set(self.i2c.scan())
            print("I2C devices detected:", [hex(x) for x in found])

        except OSError as exc:
            print("I2C scan error:", repr(exc))
            found = set()

        # Initialize only a missing/failed driver so a healthy sensor is not
        # reset when its peer is absent or recovering.
        if MPU6050_ADDRESS in (0x68, 0x69) and MPU6050_ADDRESS in found:
            if not self.mpu:
                try:
                    self.mpu = MPU6050(self.i2c, MPU6050_ADDRESS)
                    self.status["mpu6050"] = "connected"
                except (OSError, ValueError, TypeError, IndexError) as exc:
                    print("MPU6050 initialization error:", repr(exc))
                    self.mpu = None
                    self.status["mpu6050"] = "identity_or_init_error"

        else:
            self.mpu = None
            self.status["mpu6050"] = "not_found"

        # MAX30100 initialization. The driver independently checks PART_ID.
        if MAX30100_ADDRESS in found:
            if not self.pulse:
                try:
                    self.pulse = MAX30100(
                        self.i2c,
                        MAX30100_ADDRESS,
                        sample_rate_hz=MAX30100_SAMPLE_RATE_HZ,
                        window_seconds=MAX30100_WINDOW_SECONDS,
                        red_led_current=MAX30100_RED_LED_CURRENT,
                        ir_led_current=MAX30100_IR_LED_CURRENT,
                        fifo_read_limit=MAX30100_FIFO_READ_LIMIT,
                    )
                    self.status["max30100"] = "connected"
                except (OSError, ValueError, TypeError, IndexError) as exc:
                    print("MAX30100 initialization error:", repr(exc))
                    self.pulse = None
                    self.status["max30100"] = "identity_or_init_error"

        else:
            self.pulse = None
            self.status["max30100"] = "not_found"

        return self.status

    def recover_if_needed(self, now_ms):
        if all(value == "connected" for value in self.status.values()):
            return self.status

        if time.ticks_diff(now_ms, self.last_retry_ms) < 10000:
            return self.status

        self.last_retry_ms = now_ms
        return self.initialize()

    def read(self, device_id, sequence):
        now_ms = time.ticks_ms()
        self.recover_if_needed(now_ms)

        payload = {
            "device_id": device_id,
            "sequence": sequence,
            "timestamp": None,
            "heart_rate_bpm": None,
            "spo2_percent": None,
            "acceleration_m_s2": None,
            "gyroscope_deg_s": None,
            "valid": {
                "mpu6050": False,
                "max30100": False
            },
            "fresh": {"mpu6050": False, "max30100": False},
            "sensor_age_ms": {"mpu6050": None, "max30100": None},
            "sensor_status": dict(self.status)
        }

        if self.mpu:
            try:
                reading = self.mpu.read()

                if self.calibration:
                    from calibration import apply_calibration
                    reading = apply_calibration(reading, self.calibration)

                self.last_mpu_reading = dict(reading)
                self.last_mpu_at_ms = now_ms

                payload["acceleration_m_s2"] = {
                    k: reading[k] for k in ("ax", "ay", "az")
                }

                payload["gyroscope_deg_s"] = {
                    k: reading[k] for k in ("gx", "gy", "gz")
                }

                payload["valid"]["mpu6050"] = True
                payload["fresh"]["mpu6050"] = True
                self.status["mpu6050"] = "connected"

            except (OSError, ValueError, KeyError, TypeError, IndexError) as exc:
                print("MPU6050 read error:", repr(exc))
                self.status["mpu6050"] = "read_error"
                self.mpu = None

        if self.last_mpu_reading is not None:
            payload["acceleration_m_s2"] = {
                k: self.last_mpu_reading[k] for k in ("ax", "ay", "az")
            }
            payload["gyroscope_deg_s"] = {
                k: self.last_mpu_reading[k] for k in ("gx", "gy", "gz")
            }
            payload["sensor_age_ms"]["mpu6050"] = time.ticks_diff(now_ms, self.last_mpu_at_ms)

        if self.pulse:
            try:
                samples = self.pulse.read_samples()

                pulse_status = self.pulse.status(
                    samples,
                    MAX30100_SPO2_CALIBRATION_A,
                    MAX30100_SPO2_CALIBRATION_B
                )
                if samples:
                    self.last_pulse_at_ms = now_ms
                if samples and (pulse_status.get("heart_rate_bpm") is not None or
                                pulse_status.get("spo2_percent") is not None):
                    self.last_vitals_at_ms = now_ms
                for key in ("signal_quality", "fifo_overflows", "connected"):
                    if key in pulse_status:
                        self.last_pulse_status[key] = pulse_status[key]
                # Retain last calculated vitals through gaps/overflow; ages
                # below make clear they are not a current estimate.
                for key in ("heart_rate_bpm", "spo2_percent", "raw_red", "raw_ir"):
                    if pulse_status.get(key) is not None:
                        self.last_pulse_status[key] = pulse_status[key]
                self.status["max30100"] = "connected"

                payload["fresh"]["max30100"] = bool(samples)

            except (OSError, ValueError, KeyError, TypeError, IndexError) as exc:
                print("MAX30100 read error:", repr(exc))
                self.status["max30100"] = "read_error"
                self.pulse = None

        if self.last_pulse_at_ms is not None:
            payload["sensor_age_ms"]["max30100"] = time.ticks_diff(now_ms, self.last_pulse_at_ms)
        pulse_status = dict(self.last_pulse_status)
        pulse_status["connected"] = self.status["max30100"] == "connected"
        pulse_status["fresh_sample"] = payload["fresh"]["max30100"]
        pulse_status["sample_age_ms"] = payload["sensor_age_ms"]["max30100"]
        pulse_status["vitals_age_ms"] = (None if self.last_vitals_at_ms is None else
                                         time.ticks_diff(now_ms, self.last_vitals_at_ms))
        pulse_status["vitals_fresh"] = (pulse_status["vitals_age_ms"] is not None and
                                         pulse_status["vitals_age_ms"] <= 1500)
        payload["pulse_sensor"] = pulse_status
        payload["heart_rate_bpm"] = pulse_status.get("heart_rate_bpm")
        payload["spo2_percent"] = pulse_status.get("spo2_percent")
        payload["valid"]["max30100"] = (
            pulse_status["vitals_fresh"] and
            (pulse_status.get("heart_rate_bpm") is not None
             or pulse_status.get("spo2_percent") is not None)
        )

        payload["sensor_status"] = dict(self.status)
        payload["uptime_ms"] = now_ms

        return payload
