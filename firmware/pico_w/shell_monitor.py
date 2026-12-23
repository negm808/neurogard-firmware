"""Compact one-second live report for the integrated Pico W application."""


def _fmt_axes(value, keys):
    if not isinstance(value, dict):
        return "unavailable"
    try:
        return ", ".join("%s=%+.2f" % (key, value[key]) for key in keys)
    except (KeyError, TypeError, ValueError):
        return "unavailable"


def format_report(reading, gps, sensor_status, movement_state, speaker,
                  communication, wifi_connected, age_ms, gps_update_state="waiting",
                  audio_enabled=False):
    reading = reading or {}
    gps = gps or {}
    pulse = reading.get("pulse_sensor") or {}
    acceleration = _fmt_axes(reading.get("acceleration_m_s2"), ("ax", "ay", "az"))
    gyroscope = _fmt_axes(reading.get("gyroscope_deg_s"), ("gx", "gy", "gz"))
    gps_fix = bool(gps.get("fix_valid"))
    if gps_fix:
        gps_location = "%.6f, %.6f" % (gps.get("latitude"), gps.get("longitude"))
    else:
        gps_location = "no valid fix"
    red = pulse.get("raw_red", "--")
    ir = pulse.get("raw_ir", "--")
    heart_rate = reading.get("heart_rate_bpm")
    spo2 = reading.get("spo2_percent")
    queue_length = len(getattr(communication, "queue", ()))
    backend_state = getattr(communication, "backend_state", "not_checked")
    backend_error = getattr(communication, "last_backend_error", None) or "none"
    queue_drops = getattr(communication, "queue_drops", 0)
    speaker_state = "ready" if speaker and speaker.ready else ("enabled, not ready" if audio_enabled else "disabled")
    mpu_age = (reading.get("sensor_age_ms") or {}).get("mpu6050")
    ppg_age = (reading.get("sensor_age_ms") or {}).get("max30100")
    mpu_freshness = "fresh" if (reading.get("fresh") or {}).get("mpu6050") else ("stale" if mpu_age is not None else "no data")
    ppg_freshness = "fresh" if (reading.get("fresh") or {}).get("max30100") else ("stale" if ppg_age is not None else "no data")
    gps_state = gps_update_state or gps.get("input_state", "unknown")
    return ("\n--- Alzheimer Bracelet | live ---\n"
            "Sensors: MPU6050=%s/%s (age=%s ms) | MAX30100=%s/%s (age=%s ms) | INMP441=not_configured | NEO-6M=%s\n"
            "MPU6050: accel[%s] m/s^2 | gyro[%s] deg/s | motion=%s\n"
            "MAX30100: RED=%s IR=%s | HR=%s bpm | SpO2=%s%% (vitals_age=%s ms) | signal=%s | overflow_count=%s\n"
            "GPS: input=%s | fix=%s | lat,lon=%s | sats=%s | NMEA_age=%s ms | UART_age=%s ms\n"
            "Audio: MAX98357A=%s | mic/voice pipeline=not_configured | ESP32-CAM=separate device\n"
            "Freshness: acquisition=%d ms | backend=%s %s:%s (Wi-Fi=%s, queue=%d, drops=%d, error=%s)\n"
            "Movement processing: %s\n" % (
                sensor_status.get("mpu6050", "unknown"),
                mpu_freshness, "--" if mpu_age is None else mpu_age,
                sensor_status.get("max30100", "unknown"),
                ppg_freshness, "--" if ppg_age is None else ppg_age,
                gps_state, acceleration, gyroscope,
                movement_state, red, ir,
                "--" if heart_rate is None else "%.1f" % heart_rate,
                "--" if spo2 is None else "%.1f" % spo2,
                pulse.get("vitals_age_ms", "--"),
                pulse.get("signal_quality", "no data"), pulse.get("fifo_overflows", "--"),
                gps_state, str(gps_fix).lower(),
                gps_location, gps.get("satellites", "--"),
                gps.get("age_ms", "--"), gps.get("uart_age_ms", "--"),
                speaker_state, age_ms, backend_state,
                getattr(communication, "backend_host", ""),
                getattr(communication, "backend_port", ""),
                "connected" if wifi_connected else "disconnected", queue_length, queue_drops,
                backend_error, movement_state))


def print_report(*args):
    print(format_report(*args))
