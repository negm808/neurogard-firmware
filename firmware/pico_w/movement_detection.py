"""Threshold/state-machine detector. Events are possible falls, never diagnoses."""

import math


class MovementDetector:
    def __init__(self, impact_threshold_g=2.8, stillness_ms=3000, movement_threshold_g=2.4):
        self.impact_threshold_g = impact_threshold_g
        self.stillness_ms = stillness_ms
        self.movement_threshold_g = movement_threshold_g
        self.state, self.impact_at = "monitoring", None
        self.unusual_count = 0
        self.last_unusual_at = -10000

    @staticmethod
    def _elapsed(now_ms, then_ms):
        # RP2 MicroPython ticks use a power-of-two period; masking handles wrap.
        return (now_ms - then_ms) & 0x3FFFFFFF

    def update(self, accel_m_s2, gyro_deg_s, now_ms):
        # Ignore incomplete, non-numeric, or non-finite sensor frames. Reset a
        # pending candidate so a sensor dropout cannot complete a false event.
        if not isinstance(accel_m_s2, dict) or not isinstance(gyro_deg_s, dict):
            self.state, self.impact_at, self.unusual_count = "monitoring", None, 0
            return None
        try:
            acceleration = [float(accel_m_s2[key]) for key in ("ax", "ay", "az")]
            angular = [float(gyro_deg_s[key]) for key in ("gx", "gy", "gz")]
            if any(value != value or abs(value) == float("inf") for value in acceleration + angular):
                raise ValueError("non-finite reading")
        except (KeyError, TypeError, ValueError):
            self.state, self.impact_at, self.unusual_count = "monitoring", None, 0
            return None
        magnitude_g = math.sqrt(sum(v * v for v in acceleration)) / 9.80665
        angular_speed = math.sqrt(sum(v * v for v in angular))
        if self.state == "monitoring":
            if magnitude_g >= self.impact_threshold_g:
                self.state, self.impact_at = "impact_candidate", now_ms
                return None
            if magnitude_g >= self.movement_threshold_g or angular_speed >= 300:
                self.unusual_count += 1
            else:
                self.unusual_count = 0
            if self.unusual_count >= 5 and self._elapsed(now_ms, self.last_unusual_at) >= 10000:
                self.unusual_count = 0
                self.last_unusual_at = now_ms
                return {"event_type": "unusual_movement", "details": {"classification": "unconfirmed"}}
        if self.state == "impact_candidate":
            if magnitude_g >= self.movement_threshold_g or angular_speed >= 80:
                self.impact_at = now_ms
                return None
            if self._elapsed(now_ms, self.impact_at) >= self.stillness_ms:
                self.state = "monitoring"
                return {"event_type": "possible_fall", "details": {"confidence": "low", "classification": "unconfirmed"}}
            if self._elapsed(now_ms, self.impact_at) >= self.stillness_ms * 5:
                self.state = "monitoring"
        return None
