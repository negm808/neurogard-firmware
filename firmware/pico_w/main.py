"""MicroPython entry point for Raspberry Pi Pico W."""

import time
import sys
import uasyncio as asyncio

import config
from calibration import load_calibration
from communication import Communication
from gps_manager import GPSManager
from movement_detection import MovementDetector
from sensor_manager import SensorManager
import usb_link
from shell_monitor import print_report


async def sender_loop(communication):
    retry_ms = 250
    while True:
        try:
            if not communication.wlan.isconnected():
                connected = await communication.connect_wifi()
                if not connected:
                    await asyncio.sleep_ms(retry_ms)
                    retry_ms = min(retry_ms * 2, 8000)
                    continue
            if communication.queue:
                await communication.flush()
                if communication.queue:
                    await asyncio.sleep_ms(retry_ms)
                    retry_ms = min(retry_ms * 2, 8000)
                    continue
            retry_ms = 250
        except Exception as exc:
            print("Communication retry:", type(exc).__name__)
            await asyncio.sleep_ms(retry_ms)
            retry_ms = min(retry_ms * 2, 8000)
            continue
        await asyncio.sleep_ms(250)


def start_speaker(communication):
    """Start the I2S speaker server only when enabled and its real pins are configured."""
    if not getattr(config, "AUDIO_ENABLED", False):
        return None
    try:
        import speaker as speaker_module
        if not speaker_module.pins_configured(config):
            print("Speaker disabled: set I2S_SCK_PIN / I2S_WS_PIN / I2S_SD_PIN in config.py")
            return None
        spk = speaker_module.Speaker(config)
        asyncio.create_task(spk.serve_when_wifi_ready(communication.wlan))
        return spk
    except Exception as exc:
        print("Speaker disabled:", type(exc).__name__, exc)
        return None


def emit_usb_status(communication, speaker, sensor_status):
    connected = communication.wlan.isconnected()
    ip = None
    if connected:
        try:
            ip = communication.wlan.ifconfig()[0]
        except Exception:
            ip = None
    extra = {"audio_buffer": speaker.ibuf} if speaker else None
    usb_link.emit_status(connected, ip, bool(speaker and speaker.ready), sensor_status, extra)


async def main():
    calibration = None
    try:
        calibration = load_calibration("calibration.json")
    except (OSError, ValueError):
        pass
    sensors = SensorManager(calibration)
    print("Sensor status:", sensors.initialize())
    gps = GPSManager()
    movement = MovementDetector(config.FALL_IMPACT_THRESHOLD_G, config.FALL_STILLNESS_MS,
                                config.MOVEMENT_THRESHOLD_G)
    communication = Communication()
    for component, state in sensors.status.items():
        communication.send_status(component, state == "connected", {"state": state})
    asyncio.create_task(sender_loop(communication))
    usb_json = getattr(config, "USB_JSON_ENABLED", False)
    speaker = start_speaker(communication)
    if usb_json:
        emit_usb_status(communication, speaker, sensors.status)

    sequence = 0
    last_transmit = time.ticks_ms()
    last_gps = last_transmit
    last_status = last_transmit
    latest_reading = None
    latest_gps = {"latitude": None, "longitude": None, "fix_valid": False}
    latest_sensor_at = last_transmit
    latest_movement_state = getattr(movement, "state", "monitoring")
    gps_error = None
    gps_update_state = "waiting"
    last_shell_report = last_transmit
    while True:
        try:
            now = time.ticks_ms()
            latest_reading = sensors.read(config.DEVICE_ID, sequence)
            latest_sensor_at = now
            mpu_fresh = latest_reading.get("fresh", {}).get(
                "mpu6050", bool(latest_reading.get("acceleration_m_s2") and
                                 latest_reading.get("gyroscope_deg_s")))
            if (mpu_fresh and latest_reading.get("acceleration_m_s2") and
                    latest_reading.get("gyroscope_deg_s")):
                event = movement.update(latest_reading["acceleration_m_s2"], latest_reading["gyroscope_deg_s"], now)
                latest_movement_state = getattr(movement, "state", latest_movement_state)
                if event:
                    event.update({"device_id": config.DEVICE_ID,
                                  "event_id": "%s-%d-%d" % (config.DEVICE_ID, sequence, now)})
                    communication.send_event(event)

            if time.ticks_diff(now, last_transmit) >= config.TELEMETRY_INTERVAL_MS:
                communication.send_sensor(latest_reading)
                sequence += 1
                last_transmit = now
            # Drain the GPS UART on each normal acquisition pass so its small
            # hardware buffer cannot fill between five-second telemetry posts.
            try:
                gps_data = gps.read()
                latest_gps = gps_data
                gps_error = None
                gps_update_state = gps_data.get("input_state", "state_unknown")
            except Exception as exc:
                gps_error = type(exc).__name__
                gps_update_state = "read error"
                gps_data = latest_gps
            if time.ticks_diff(now, last_gps) >= 5000:
                gps_payload = dict(gps_data)
                for local_field in ("age_ms", "uart_age_ms", "input_state"):
                    gps_payload.pop(local_field, None)
                gps_payload.update({"device_id": config.DEVICE_ID})
                communication.send_gps(gps_payload)
                if usb_json:
                    usb_link.emit_gps(gps_payload)
                last_gps = now
            if time.ticks_diff(now, last_shell_report) >= 1000:
                print_report(latest_reading, latest_gps, sensors.status,
                             latest_movement_state, speaker, communication,
                             communication.wlan.isconnected(),
                             time.ticks_diff(now, latest_sensor_at), gps_update_state,
                             getattr(config, "AUDIO_ENABLED", False))
                if gps_error:
                    print("GPS communication error:", gps_error)
                last_shell_report = now
            if time.ticks_diff(now, last_status) >= 30000:
                for component, state in sensors.status.items():
                    communication.send_status(component, state == "connected", {"state": state})
                communication.send_status("wifi", communication.wlan.isconnected())
                if usb_json:
                    emit_usb_status(communication, speaker, sensors.status)
                last_status = now
            await asyncio.sleep_ms(config.SENSOR_SAMPLE_INTERVAL_MS)
        except Exception as exc:
            print("Main loop exception; continuing acquisition:", type(exc).__name__, repr(exc))
            try:
                sys.print_exception(exc)
            except AttributeError:
                # CPython test runner fallback; MicroPython prints full traceback above.
                pass
            await asyncio.sleep_ms(100)


if __name__ == "__main__":
    asyncio.run(main())
