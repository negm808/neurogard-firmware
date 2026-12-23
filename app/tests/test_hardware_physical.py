"""PHYSICAL hardware tests. Skipped unless HARDWARE_TESTS=1 and the devices are connected
and configured in .env. Nothing here is simulated."""
import time

import pytest

from ai.esp32_camera import ESP32Camera
from config.camera_settings import CameraSettings
from config.hardware_settings import HardwareSettings

pytestmark = pytest.mark.hardware


def test_esp32_snapshot_and_status():
    cam = ESP32Camera(CameraSettings.from_env())
    ok, msg = cam.test_connection()
    assert ok, msg
    if cam.settings.status_url:
        st = cam.fetch_status()
        assert st and st["camera_ok"], st
        print("sensor:", st.get("sensor"))


def test_esp32_stream_reconnects_after_power_cycle():
    from ai.camera_stream import CameraStream
    stream = CameraStream(ESP32Camera(CameraSettings.from_env()))
    stream.start()
    time.sleep(5)
    assert stream.connected
    print("Unplug the ESP32-CAM now (15 s)...")
    time.sleep(15)
    assert not stream.connected
    print("Plug it back in (40 s)...")
    for _ in range(40):
        time.sleep(1)
        if stream.connected:
            break
    stream.stop()
    assert stream.latest_frame() is not None


def test_pico_serial_status_and_gps():
    from hardware.pico_link import PicoLink
    link = PicoLink(HardwareSettings.from_env())
    link.start()
    time.sleep(12)
    link.stop()
    assert link.last_status, link.last_error
    print("status:", link.last_status, "gps:", link.latest_gps())


def test_pico_speaker_plays_tone():
    import numpy as np
    from hardware.pico_audio import PicoAudioClient
    t = np.arange(16000) / 16000
    ok, msg = PicoAudioClient(HardwareSettings.from_env()).play_pcm(0.2 * np.sin(2 * np.pi * 440 * t))
    assert ok, msg
